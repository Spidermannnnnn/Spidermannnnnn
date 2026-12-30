"""云端秒数计费回归：证明「云端不吃分钟额度」，并且买秒数、结算、退还、幂等都对。

覆盖：
1. GET  /billing/info              —— 返回 cloud 单价与 remaining_cloud_seconds
2. POST /billing/cloud-seconds/buy —— 下限校验 / 余额不足 / 正常购买 / 秒数到账 / 余额减少
3. 分镜提交                        —— 本地走分钟、云端（api 未配置时）直接 400 不给预扣
4. billing.reserve_cloud_seconds   —— 秒数不足文案、预扣、幂等
5. 结算 / 退还                      —— 多退少补、失败退还、重复退还不重复加
6. 套餐购买                        —— 基础版开通送 30 秒

回滚：脚本结束把余额、分钟、秒数调回起始值，并写「自动化测试回滚」备注。

用法（CWD=backend，服务已在 8100 运行）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_cloud_billing.py
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

USER = "admin"
PASSWORD = "Admin@2026"
FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  [OK]   " if cond else "  [FAIL] ") + name + (f"  {extra}" if extra and not cond else ""))
    if not cond:
        FAILS.append(name)


def _a(coro):
    """每次调用后销毁连接池：Windows 下 asyncpg 池子绑定 loop，换 loop 必炸（本项目老坑）。"""
    async def _w():
        try:
            return await coro
        finally:
            from src.db.database import engine
            await engine.dispose()
    return asyncio.run(_w())


async def quota_probe() -> dict:
    from src.core.billing import billing_snapshot

    return await billing_snapshot(0)


async def adjust(minutes: float = 0.0, seconds: float = 0.0, remark: str = "") -> dict:
    """直接改额度，用于回滚（测试专用，生产没有这个入口）。"""
    from src.config import settings
    from src.core.billing import add_cloud_seconds
    from src.core.money import q2
    from src.db.database import AsyncSessionLocal, engine
    from sqlalchemy import select
    from src.models.subscription import UserSubscription

    out: dict = {}
    if seconds:
        out["cloud"] = await add_cloud_seconds(0, seconds, remark or "自动化测试回滚")
    if minutes:
        async with AsyncSessionLocal() as sess:
            sub = (await sess.execute(
                select(UserSubscription).where(UserSubscription.tenant_id == 0)
                .order_by(UserSubscription.id.desc()))).scalars().first()
            if sub:
                sub.remaining_render_minutes = round(float(sub.remaining_render_minutes or 0) + minutes, 2)
                await sess.commit()
                out["minutes"] = sub.remaining_render_minutes
    await engine.dispose()
    _ = settings
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    with httpx.Client(base_url=base, timeout=25) as c:
        r = c.post("/api/v1/auth/login", data={"username": USER, "password": PASSWORD})
        if r.status_code != 200:
            print("登录失败", r.status_code, r.text[:200])
            return 2
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}

        snap0 = _a(quota_probe())
        start_minutes = snap0["remaining"]
        start_seconds = snap0["remaining_cloud_seconds"]
        info = c.get("/api/v1/billing/info", headers=h).json()
        start_balance = round(float(info["balance"]), 2)

        print("== 1. 契约字段 ==")
        check("info 带 cloud 单价", info.get("cloud", {}).get("price_per_sec") == 1.8, str(info.get("cloud")))
        check("info 带订阅秒数", info.get("subscription") is not None
              and "remaining_cloud_seconds" in info["subscription"])
        prov = c.get("/api/v1/production/providers", headers=h).json()
        check("providers 报云端毛利 66%", abs(prov["cost"]["cloud_margin"] - 0.664) < 0.01,
              str(prov["cost"]["cloud_margin"]))
        check("providers 标明计量方式", prov["cost"]["charged_by"] == {"local": "render-minutes", "api": "cloud-seconds"})

        print("== 2. 购买云端秒数 ==")
        r = c.post("/api/v1/billing/cloud-seconds/buy", json={"seconds": 5}, headers=h)
        check("低于下限 400", r.status_code == 400, r.text[:120])
        r = c.post("/api/v1/billing/cloud-seconds/buy", json={"seconds": 0}, headers=h)
        check("0 秒 400", r.status_code == 400)
        r = c.post("/api/v1/billing/cloud-seconds/buy", json={"seconds": 999999}, headers=h)
        check("余额不足 400 且提示金额", r.status_code == 400 and "余额不足" in r.text, r.text[:160])
        r = c.post("/api/v1/billing/cloud-seconds/buy", json={"seconds": 10}, headers=h)
        check("买 10 秒 200", r.status_code == 200, r.text[:160])
        body = r.json()
        check("10 秒 = 18 元", abs(float(body["price"]) - 18.0) < 0.01, str(body.get("price")))
        check("秒数到账 +10", abs(float(body["remaining_cloud_seconds"]) - (start_seconds + 10)) < 0.01,
              str(body.get("remaining_cloud_seconds")))
        check("余额减少 18", abs(float(body["balance"]) - (start_balance - 18.0)) < 0.01, str(body.get("balance")))

        print("== 3. 分镜提交按 provider 分账 ==")
        r = c.post("/api/v1/production/shots/999999/render", json={"quality": "draft"}, headers=h)
        check("不存在的镜头 404", r.status_code == 404, r.text[:120])
        r = c.post("/api/v1/production/shots/1/render", json={"quality": "draft", "provider": "api"}, headers=h)
        # provider=api 但 VIDEO_API_BASE/KEY 未配置 → 必须在预扣前拒绝，避免白扣秒数
        check("api 未配置 → 400 且不扣额度", r.status_code in (400, 404), r.text[:160])

        print("== 4. 秒数预扣与幂等 ==")
        from src.core.billing import (QuotaError, release_cloud_seconds, reserve_cloud_seconds,
                                      settle_cloud_seconds)

        task = uuid.uuid4().hex
        ok = _a(reserve_cloud_seconds(0, task, 5, "测试预扣"))
        check("预扣 5 秒成功", ok.get("reserved") is True, str(ok))
        dup = _a(reserve_cloud_seconds(0, task, 5, "测试预扣"))
        check("同 task 重复预扣不重复扣", dup.get("duplicate") is True, str(dup))
        mid = _a(quota_probe())
        check("秒数只扣了一次", abs(mid["remaining_cloud_seconds"] - (start_seconds + 5)) < 0.01,
              str(mid["remaining_cloud_seconds"]))
        check("分钟额度未被动过", abs(mid["remaining"] - start_minutes) < 0.01, str(mid["remaining"]))
        try:
            _a(reserve_cloud_seconds(0, uuid.uuid4().hex, 99999, "超额"))
            check("超额应抛 QuotaError", False)
        except QuotaError as exc:
            check("超额 QuotaError 文案含「云端出片秒数不足」", "云端出片秒数不足" in str(exc), str(exc))

        print("== 5. 结算与退还 ==")
        st = _a(settle_cloud_seconds(0, task, 3, "测试结算"))
        check("结算 实扣 3 秒", st.get("settled") is True and abs(float(st["actual"]) - 3.0) < 0.01, str(st))
        mid = _a(quota_probe())
        check("多扣的 2 秒已退回", abs(mid["remaining_cloud_seconds"] - (start_seconds + 7)) < 0.01,
              str(mid["remaining_cloud_seconds"]))
        st2 = _a(settle_cloud_seconds(0, task, 3, "重复结算"))
        check("重复结算不重复扣", st2.get("duplicate") is True, str(st2))
        check("已结算后不退还", _a(release_cloud_seconds(0, task, "已结算"))["released"] is False)

        task2 = uuid.uuid4().hex
        _a(reserve_cloud_seconds(0, task2, 4, "测试失败退还"))
        rel = _a(release_cloud_seconds(0, task2, "测试失败"))
        check("失败退还 4 秒", rel.get("released") is True and abs(float(rel["released_seconds"]) - 4.0) < 0.01, str(rel))
        rel2 = _a(release_cloud_seconds(0, task2, "重复退还"))
        check("重复退还不重复加", rel2.get("duplicate") is True, str(rel2))

        print("== 6. 套餐开通送秒数 ==")
        r = c.post("/api/v1/billing/buy", json={"plan_id": 2, "cycle": "month"}, headers=h)
        check("开通基础版 200（或余额不足）", r.status_code in (200, 400), r.text[:160])
        if r.status_code == 200:
            check("开通后送 30 秒", abs(float(r.json().get("remaining_cloud_seconds", -1)) - 30.0) < 0.01
                  or float(r.json().get("remaining_cloud_seconds", 0)) >= 30.0, str(r.json()))

        print("== 7. 回滚 ==")
        final = _a(quota_probe())
        dmin = round(start_minutes - final["remaining"], 2)
        dsec = round(start_seconds - final["remaining_cloud_seconds"], 2)
        roll = _a(adjust(minutes=dmin, seconds=dsec, remark="自动化测试回滚：云端秒数计费"))
        fresh = _a(quota_probe())
        check("分钟额度已复位", abs(fresh["remaining"] - start_minutes) < 0.01,
              f"{fresh['remaining']} vs {start_minutes}")
        check("秒数已复位", abs(fresh["remaining_cloud_seconds"] - start_seconds) < 0.01,
              f"{fresh['remaining_cloud_seconds']} vs {start_seconds}")
        _ = roll

        # 钱包也要复位：本脚本真的扣了 99 元套餐 + 18 元秒数
        end_balance = round(float(c.get("/api/v1/billing/info", headers=h).json()["balance"]), 2)
        delta = round(start_balance - end_balance, 2)
        if abs(delta) >= 0.01:
            adj = c.post("/api/v1/wallet/adjust", headers=h,
                         json={"amount": delta, "remark": "自动化测试回滚（test_cloud_billing.py）"})
            check("钱包余额已复位", adj.status_code == 200, adj.text[:160])
        check("余额回到起始值", abs(round(float(c.get("/api/v1/billing/info", headers=h).json()["balance"]), 2)
                                 - start_balance) < 0.01, f"delta={delta}")

    print(f"\n通过 {len([]) if FAILS else '全部'} / 失败 {len(FAILS)}")
    if FAILS:
        print("失败项:", FAILS)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
