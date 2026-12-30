"""云端计量的任务级端到端：真跑 Celery 任务体，验证「按秒扣 / 失败退」。

为什么用 mock provider：本机没有 VIDEO_API_BASE/KEY（也只有 mock 能真出片），
但 meter 是 _enqueue 算好后作为任务入参贯穿的，任务体不重算 meter，
所以用 meter="cloud" 跑任务，走的正是云端计费那条结算/退还路径。

覆盖：
1. 借 /subscription/cloud-seconds/buy 买 20 秒 → 36 元、秒数到账
2. 任务成功（meter=cloud）→ 扣 5 秒、镜头 ready、写 cloud 流水
3. 预扣 4 秒 + 任务失败（provider=api 未配置）→ 全额退秒、写 cloud_refund
4. 分钟额度全程不动（云端不吃本地额度）
5. 回滚：删测试镜头、秒数复位、余额复位

用法（CWD=backend）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_cloud_task.py
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FAILS: list[str] = []
TENANT = 0


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  [OK]   " if cond else "  [FAIL] ") + name + (f"  {extra}" if extra and not cond else ""))
    if not cond:
        FAILS.append(name)


def _a(coro):
    """每次结束后销毁 asyncpg 池（Windows 上池子绑 loop，换 loop 必炸）。"""
    async def _w():
        try:
            return await coro
        finally:
            from src.db.database import engine
            await engine.dispose()
    return asyncio.run(_w())


async def _snapshot() -> dict:
    from src.core.billing import billing_snapshot
    return await billing_snapshot(TENANT)


async def _shot_row(shot_id: int) -> dict:
    from src.db.database import AsyncSessionLocal
    from src.models.production import ProdShot

    async with AsyncSessionLocal() as sess:
        s = await sess.get(ProdShot, shot_id)
        if s is None:
            return {}
        return {"status": s.status, "output_url": s.output_url, "error": s.last_error or "",
                "version": int(s.version or 0)}


async def _cloud_records(limit: int = 15) -> list[dict]:
    from sqlalchemy import select
    from src.db.database import AsyncSessionLocal
    from src.models.subscription import BillingRecord

    async with AsyncSessionLocal() as sess:
        rows = (await sess.execute(
            select(BillingRecord).where(BillingRecord.tenant_id == TENANT)
            .order_by(BillingRecord.id.desc()).limit(limit))).scalars().all()
        return [{"type": r.consume_type, "sec": float(r.consume_seconds or 0), "remark": r.remark or ""}
                for r in rows]


async def _drama_id() -> int:
    from sqlalchemy import select
    from src.db.database import AsyncSessionLocal
    from src.models.drama import Drama

    async with AsyncSessionLocal() as sess:
        did = (await sess.execute(
            select(Drama.id).where(Drama.tenant_id == TENANT).order_by(Drama.id))).scalars().first()
    return int(did or 1)


async def _purge(shot_id: int) -> None:
    from src.db.database import AsyncSessionLocal
    from src.models.production import ProdShot

    async with AsyncSessionLocal() as sess:
        s = await sess.get(ProdShot, shot_id)
        if s:
            await sess.delete(s)
            await sess.commit()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    snap0 = _a(_snapshot())
    start_min, start_sec = snap0["remaining"], snap0["remaining_cloud_seconds"]

    with httpx.Client(base_url=base, timeout=30) as c:
        tok = c.post("/api/v1/auth/login",
                     data={"username": "admin", "password": "Admin@2026"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        bal0 = round(float(c.get("/api/v1/billing/info", headers=h).json()["balance"]), 2)

        print("== 1. 买 20 秒 ==")
        r = c.post("/api/v1/subscription/cloud-seconds/buy", json={"seconds": 20}, headers=h)
        check("subscription 入口买秒 200", r.status_code == 200, r.text[:160])
        if r.status_code != 200:
            return 2
        check("20 秒 = 36 元", abs(float(r.json()["price"]) - 36.0) < 0.01, str(r.json().get("price")))
        check("秒数 +20", abs(float(r.json()["remaining_cloud_seconds"]) - (start_sec + 20)) < 0.01,
              str(r.json().get("remaining_cloud_seconds")))

        print("== 2. 建临时镜头 ==")
        drama_id = _a(_drama_id())
        cr = c.post("/api/v1/production/shots", headers=h, json={
            "drama_id": drama_id, "episode": 1, "seq": 9901, "title": "云端计量测试镜头",
            "prompt": "测试用镜头，跑完即删", "duration_sec": 5.0, "aspect": "9:16",
            "quality": "draft",
        })
        check("建镜头 200", cr.status_code in (200, 201), cr.text[:200])
        if cr.status_code not in (200, 201):
            return 2
        shot_id = int(cr.json()["id"])
        print(f"   shot_id={shot_id} drama_id={drama_id}")

        from src.core.billing import reserve_cloud_seconds
        from src.tasks.prod_shot_task import render_prod_shot

        print("== 3. 云端任务成功：扣秒 ==")
        task1 = uuid.uuid4().hex
        render_prod_shot.run(shot_id, task1, TENANT, 5.0, "draft", "mock", "cloud")
        row = _a(_shot_row(shot_id))
        check("任务完成镜头 ready", row.get("status") == "ready", str(row.get("status")))
        check("产出地址非空", bool(row.get("output_url")), row.get("output_url") or "")
        mid = _a(_snapshot())
        check("云端秒数扣 5", abs(mid["remaining_cloud_seconds"] - (start_sec + 15)) < 0.01,
              str(mid["remaining_cloud_seconds"]))
        check("分钟额度未动（云端不吃本地额度）", abs(mid["remaining"] - start_min) < 0.01,
              f"{mid['remaining']} vs {start_min}")
        recs = _a(_cloud_records())
        check("写 cloud 结算流水 5 秒",
              any(x["type"] == "cloud" and abs(x["sec"] - 5.0) < 0.01 for x in recs),
              str([x for x in recs if x["type"].startswith("cloud")]))

        print("== 4. 云端任务失败：退秒 ==")
        task2 = uuid.uuid4().hex
        _a(reserve_cloud_seconds(TENANT, task2, 4, "云端任务测试预扣"))
        render_prod_shot.run(shot_id, task2, TENANT, 4.0, "draft", "api", "cloud")
        row2 = _a(_shot_row(shot_id))
        check("失败镜头落 failed", row2.get("status") == "failed", str(row2.get("status")))
        check("错误信息非空", bool(row2.get("error")), row2.get("error") or "")
        after = _a(_snapshot())
        check("4 秒全额退回", abs(after["remaining_cloud_seconds"] - (start_sec + 15)) < 0.01,
              str(after["remaining_cloud_seconds"]))
        recs2 = _a(_cloud_records())
        check("写 cloud_refund 流水",
              any(x["type"] == "cloud_refund" for x in recs2),
              str([x for x in recs2 if x["type"].startswith("cloud")]))

        print("== 5. 回滚 ==")
        _a(_purge(shot_id))
        check("测试镜头已删除", _a(_shot_row(shot_id)) == {}, "残留")

        from src.core.billing import add_cloud_seconds

        final = _a(_snapshot())
        dsec = start_sec - final["remaining_cloud_seconds"]
        if abs(dsec) > 0.001:
            _a(add_cloud_seconds(TENANT, dsec, "自动化测试回滚：云端任务计量"))
        fresh = _a(_snapshot())
        check("秒数复位", abs(fresh["remaining_cloud_seconds"] - start_sec) < 0.01,
              f"{fresh['remaining_cloud_seconds']} vs {start_sec}")

        end_bal = round(float(c.get("/api/v1/billing/info", headers=h).json()["balance"]), 2)
        if abs(end_bal - bal0) >= 0.01:
            adj = c.post("/api/v1/wallet/adjust", headers=h,
                         json={"amount": round(bal0 - end_bal, 2),
                               "remark": "自动化测试回滚（test_cloud_task.py）"})
            check("钱包复位", adj.status_code == 200, adj.text[:160])

    print(f"\n失败 {len(FAILS)}")
    if FAILS:
        print("失败项:", FAILS)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
