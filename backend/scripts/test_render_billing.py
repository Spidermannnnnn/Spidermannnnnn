"""渲染额度两段式计费回归（预扣 → 结算 / 退还），直接打 core 层，不依赖 HTTP / Celery。

为什么单独做：渲染额度是「钱」性质的东西，Celery 重试、调度器回收、用户重复点提交都会
重复触发扣费路径，必须验证幂等与净额守恒。本脚本用合成租户（900001），跑完自清。

验收口径：
1. reserve 扣额度且落 render_reserve 流水；
2. 同 task_id 再 reserve → duplicate，不再扣；
3. settle（实际 < 预扣）→ 差额退回，净额 = 实际；同 task 再 settle → duplicate；
4. 超额预扣（reserve 后 release）→ 额度完全回来，且 release 幂等；
5. 已结算的任务 release → 不退款（避免"跑成功又退款"）；
6. 最终净额守恒：初值 - Σ(render) + Σ(refund) == 余额。
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from src.core.billing import (  # noqa: E402
    QuotaError,
    billing_snapshot,
    release_render_minutes,
    reserve_render_minutes,
    settle_render_minutes,
)
from src.db.database import AsyncSessionLocal  # noqa: E402
from src.models.subscription import BillingRecord, UserSubscription  # noqa: E402

TENANT = 900001
START = 100.0
PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


async def reset() -> None:
    async with AsyncSessionLocal() as s:
        await s.execute(delete(BillingRecord).where(BillingRecord.tenant_id == TENANT))
        await s.execute(delete(UserSubscription).where(UserSubscription.tenant_id == TENANT))
        s.add(UserSubscription(tenant_id=TENANT, plan_id=None,
                               remaining_render_minutes=START, remaining_storage_gb=10.0))
        await s.commit()


async def cleanup() -> None:
    async with AsyncSessionLocal() as s:
        await s.execute(delete(BillingRecord).where(BillingRecord.tenant_id == TENANT))
        await s.execute(delete(UserSubscription).where(UserSubscription.tenant_id == TENANT))
        await s.commit()


async def remain() -> float:
    async with AsyncSessionLocal() as s:
        sub = (await s.execute(
            select(UserSubscription).where(UserSubscription.tenant_id == TENANT)
        )).scalars().first()
        return round(float(sub.remaining_render_minutes), 2)


async def main() -> int:
    await reset()
    t1 = "test-" + uuid.uuid4().hex[:12]

    print("\n[1] 预扣 8 分钟")
    r = await reserve_render_minutes(TENANT, t1, 8)
    check("reserve 返回 reserved=True", r.get("reserved") is True)
    check("余额 100 → 92", await remain() == 92.0, str(await remain()))

    print("\n[2] 同 task_id 重复预扣（Celery 重试 / 用户双击）")
    r2 = await reserve_render_minutes(TENANT, t1, 8)
    check("第二次是 duplicate", r2.get("duplicate") is True)
    check("余额仍 92", await remain() == 92.0, str(await remain()))

    print("\n[3] 结算：实际只用了 5 分钟（预扣多了 3）")
    st = await settle_render_minutes(TENANT, t1, 5, "测试结算")
    check("settle 成功", st.get("settled") is True)
    check("差额 delta=-3", round(float(st.get("delta")), 2) == -3.0, str(st.get("delta")))
    check("余额 92 → 95（返回 3 分钟）", await remain() == 95.0, str(await remain()))
    st2 = await settle_render_minutes(TENANT, t1, 5, "重复结算")
    check("重复 settle 是 duplicate", st2.get("duplicate") is True)
    check("余额仍 95", await remain() == 95.0, str(await remain()))

    print("\n[4] 已结算后再 release（失败回滚双保险）——不应退钱")
    rl = await release_render_minutes(TENANT, t1, "已结算后误调用")
    check("release 被拒且原因 already_settled", rl.get("reason") == "already_settled", str(rl))
    check("余额仍 95", await remain() == 95.0, str(await remain()))

    print("\n[5] 预扣后任务失败 → 全额退还 + 幂等")
    t2 = "test-" + uuid.uuid4().hex[:12]
    await reserve_render_minutes(TENANT, t2, 10)
    check("预扣后余额 85", await remain() == 85.0, str(await remain()))
    rl2 = await release_render_minutes(TENANT, t2, "渲染失败")
    check("release 成功", rl2.get("released") is True)
    check("余额回到 95", await remain() == 95.0, str(await remain()))
    rl3 = await release_render_minutes(TENANT, t2, "重复释放")
    check("重复 release 是 duplicate", rl3.get("duplicate") is True)
    check("余额仍 95", await remain() == 95.0, str(await remain()))

    print("\n[6] 额度不足时预扣应抛 QuotaError 且不改余额")
    try:
        await reserve_render_minutes(TENANT, "test-over-" + uuid.uuid4().hex[:8], 999)
        check("超额预扣被拒", False, "没有抛 QuotaError")
    except QuotaError as e:
        check("超额预扣被拒", True, str(e)[:40])
    check("余额仍 95", await remain() == 95.0, str(await remain()))

    print("\n[7] 净额守恒：初值 100 - 真实消费 == 余额")
    snap = await billing_snapshot(TENANT)
    by = snap["by_type"]
    net = round(snap["consumed_minutes"], 2)
    # 因为 t1 预扣 8 又结算 5，净消费应为 5；t2 全退，净消费 0
    check("真实消费 == 5（预扣+调整+退还）", net == 5.0, f"{by} consumed={net}")
    check("100 - 消费 == 余额", round(START - net, 2) == await remain(), f"remain={await remain()}")
    check("调整流水已落库（-3）", by.get("render_adjust") == -3.0, str(by))

    await cleanup()
    print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
    if FAIL:
        print("失败项：" + "、".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
