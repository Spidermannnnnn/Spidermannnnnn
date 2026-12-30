"""渲染任务预扣 → 结算/退还的端到端回归（真走 Celery，不发假数据）。

用一条空画布（nodes 为空）提交任务：渲染链必然失败，正好验证「失败退还预扣」这条路径。
如果哪天它居然成功了，那就验证「成功按实际结算」（额度按 estimate 结算）。
两种情况都必须满足：额度不会被永久占用、任务一定收敛到终态、流水里能对上账。

用法：python scripts\\test_render_refund_e2e.py [--base http://127.0.0.1:8100] [--timeout 90]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from src.db.database import AsyncSessionLocal  # noqa: E402
from src.models.subscription import BillingRecord  # noqa: E402

PASS, FAIL = [], []


def fetch_types(task_id: str) -> list[str]:
    """直接查流水（/billing/info 的 usage 只回最近 20 条，且不带 task_id）。"""

    async def _q():
        async with AsyncSessionLocal() as s:
            rows = (await s.execute(
                select(BillingRecord).where(BillingRecord.task_id == task_id)
            )).scalars().all()
            return sorted({r.consume_type for r in rows if r.consume_type})

    return asyncio.run(_q())


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    ap.add_argument("--timeout", type=int, default=90)
    a = ap.parse_args()

    c = httpx.Client(base_url=a.base, timeout=30)
    tok = c.post("/api/v1/auth/login", data={"username": "admin", "password": "Admin@2026"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}

    before = c.get("/api/v1/billing/info", headers=h).json()["subscription"]["remaining_render_minutes"]
    print(f"提交前剩余额度：{before}")

    est = 3.0
    r = c.post("/api/v1/drama-render/create", headers=h,
               json={"name": "预扣结算E2E", "flow_graph": {"nodes": [], "edges": []}, "estimate_minutes": est})
    check("提交成功 200", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
    if r.status_code != 200:
        print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
        return 1
    task = r.json()
    task_id = task["task_id"]

    mid = c.get("/api/v1/billing/info", headers=h).json()["subscription"]["remaining_render_minutes"]
    check(f"提交即预扣 {est:g} 分钟", abs(float(mid) - (float(before) - est)) < 1e-6, f"{before} → {mid}")

    deadline = time.time() + a.timeout
    status = None
    while time.time() < deadline:
        t = c.get(f"/api/v1/drama-render/{task_id}", headers=h).json()
        status = t["status"]
        if status in ("success", "failed", "cancelled"):
            break
        time.sleep(2)
    check("任务在超时内到达终态", status in ("success", "failed"), f"status={status}")

    after = c.get("/api/v1/billing/info", headers=h).json()["subscription"]["remaining_render_minutes"]
    types = fetch_types(task_id)
    print(f"终态={status} 额度 {before} → {mid} → {after}，流水类型={types}")

    if status == "failed":
        check("失败后额度全额退回", abs(float(after) - float(before)) < 1e-6, f"{before} vs {after}")
        check("留下 render_refund 退还流水", "render_refund" in types, str(types))
    else:
        check("成功后按实际结算（= 预扣量）", abs(float(after) - (float(before) - est)) < 1e-6, str(after))
        check("留下 render 结算流水", "render" in types, str(types))
    check("预扣流水一定存在", "render_reserve" in types, str(types))

    c.close()
    print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
    if FAIL:
        print("失败项：" + "、".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
