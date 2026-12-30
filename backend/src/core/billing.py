"""渲染时长计费：配额校验、扣减、流水落库

对应表：
- user_subscription.remaining_render_minutes  剩余可用渲染分钟
- billing_record                              消费流水（consume_type=render）

约定：分钟是「配额」不是金额，用 float + round(2) 即可；
金额一律走 src.core.money 的 Decimal 口径。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from src.db.database import AsyncSessionLocal
from src.models.subscription import BillingRecord, UserSubscription


class QuotaError(RuntimeError):
    """配额不足"""


def _tenant_int(tenant_id) -> int:
    try:
        return int(str(tenant_id).strip())
    except (TypeError, ValueError) as exc:
        raise QuotaError(f"非法租户 ID：{tenant_id}") from exc


import logging
_tlog = logging.getLogger("tenant.fallback")

def tenant_of(user) -> int:
    """从登录用户解析租户.

    [阶段1] 保留兜底但记录告警, 摸清还有哪些请求落 0.
    [阶段2] 观测干净后再改抛 403.
    """
    from src.config import settings
    tid = int(getattr(user, "tenant_id", 0) or 0)
    if tid:
        return tid
    default = int(getattr(settings, "DEFAULT_TENANT_ID", 0) or 0)
    if bool(getattr(settings, "TENANT_STRICT_MODE", False)):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="tenant context required")
    import inspect, os
    try:
        where = os.path.basename(inspect.stack()[1].filename) + ":" + str(inspect.stack()[1].lineno)
    except Exception:
        where = "?"
    _tlog.error("[TENANT_FALLBACK] user=%s default=%s caller=%s", getattr(user, "id", "?"), default, where)
    print(f"[TENANT_FALLBACK] user={getattr(user,'id','?')} default={default} caller={where}", flush=True)
    return default
def _minutes(v) -> float:
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


async def _subscription(db, tenant_id: int) -> UserSubscription | None:
    res = await db.execute(
        select(UserSubscription)
        .where(UserSubscription.tenant_id == tenant_id)
        .order_by(UserSubscription.id.desc())
    )
    return res.scalars().first()


async def check_render_quota(tenant_id, minutes: float = 0.0, db=None) -> dict:
    """校验剩余渲染时长是否够用。

    不足时抛 QuotaError（由路由层转成 400/403）；返回配额快照便于前端展示。
    """
    tid = _tenant_int(tenant_id)
    need = _minutes(minutes)

    async def _run(session):
        sub = await _subscription(session, tid)
        if not sub:
            raise QuotaError("当前租户没有有效订阅，请先购买套餐")
        if sub.expire_at and sub.expire_at < datetime.utcnow():
            raise QuotaError(f"订阅已过期（{sub.expire_at:%Y-%m-%d}）")
        remain = _minutes(sub.remaining_render_minutes)
        if remain + 1e-9 < need:
            raise QuotaError(f"渲染时长不足：需要 {need:g} 分钟，剩余 {remain:g} 分钟")
        return {"tenant_id": tid, "remaining": remain, "need": need, "sub_id": sub.id}

    if db is not None:
        return await _run(db)
    async with AsyncSessionLocal() as session:
        return await _run(session)


async def deduct_render_minutes(tenant_id, task_id: str, minutes: float, remark: str = "",
                                db=None) -> dict:
    """扣减渲染时长并写一条 billing_record。

    幂等：同一个 task_id 已扣过则直接返回上次结果，避免 Celery 重试导致重复计费。
    注意：新代码请用 reserve → settle 两段式（见下方），这个函数保留给「没有预扣」的历史路径。
    """
    tid = _tenant_int(tenant_id)
    cost = _minutes(minutes)

    async def _run(session):
        if task_id:
            existed = await session.execute(
                select(BillingRecord).where(
                    BillingRecord.task_id == task_id,
                    BillingRecord.consume_type == "render",
                )
            )
            hit = existed.scalars().first()
            if hit:
                return {"deducted": False, "duplicate": True,
                        "consume_minutes": _minutes(hit.consume_minutes)}

        sub = await _subscription(session, tid)
        if not sub:
            raise QuotaError("当前租户没有有效订阅，无法扣减渲染时长")
        remain = _minutes(sub.remaining_render_minutes)
        if remain + 1e-9 < cost:
            raise QuotaError(f"渲染时长不足：需要 {cost:g} 分钟，剩余 {remain:g} 分钟")

        sub.remaining_render_minutes = round(remain - cost, 2)
        session.add(BillingRecord(
            tenant_id=tid,
            task_id=task_id or "",
            consume_type="render",
            consume_minutes=cost,
            consume_gb=0.0,
            remark=(remark or "短剧渲染")[:200],
        ))
        await session.commit()
        return {"deducted": True, "duplicate": False, "consume_minutes": cost,
                "remaining": sub.remaining_render_minutes}

    if db is not None:
        return await _run(db)
    async with AsyncSessionLocal() as session:
        return await _run(session)


# ---------------------------------------------------------------------------
# 两段式计费：预扣（reserve）→ 结算（settle）/ 退还（release）
#
# 为什么要两段：渲染是长任务（几分钟到几十分钟），如果只在成功后扣费，用户可以在
# 「余额够跑一次」的情况下并发提交 20 个任务，全都跑成功再扣，扣不上就白嫖算力；
# 如果只在提交时扣、失败不还，那就是用户吃亏。所以提交时预扣、成功按实际结算、
# 失败/超时退还。
#
# 幂等靠 billing_record 里的 (task_id, consume_type) 状态判断：
#   render_reserve 存在 → 已预扣；render 存在 → 已结算；render_refund 存在 → 已退还。
# 所有函数都「按 task_id 可重复调用而不重复记账」，Celery 重试、调度器回收、
# 用户手动重试都不会把钱扣两遍。
# ---------------------------------------------------------------------------
RESERVE_TYPE = "render_reserve"
SETTLE_TYPE = "render"
REFUND_TYPE = "render_refund"
ADJUST_TYPE = "render_adjust"

# 云端出片（ApiProvider）走秒级单独计量，与渲染分钟完全分开：
# 云端成本 0.605 元/秒 ≈ 36 元/分钟，混进 99 元/60 分钟的套餐里必亏。
CLOUD_RESERVE_TYPE = "cloud_reserve"
CLOUD_SETTLE_TYPE = "cloud"
CLOUD_REFUND_TYPE = "cloud_refund"
CLOUD_ADJUST_TYPE = "cloud_adjust"

METER_MINUTES = "minutes"
METER_CLOUD = "cloud"


async def _find_record(session, tenant_id: int, task_id: str, ctype: str):
    res = await session.execute(
        select(BillingRecord).where(
            BillingRecord.tenant_id == tenant_id,
            BillingRecord.task_id == task_id,
            BillingRecord.consume_type == ctype,
        )
    )
    return res.scalars().first()


async def reserve_render_minutes(tenant_id, task_id: str, minutes: float, remark: str = "") -> dict:
    """提交渲染任务时预扣额度。额度不足抛 QuotaError（路由层转 400）。"""
    tid = _tenant_int(tenant_id)
    need = _minutes(minutes)
    if need <= 0:
        return {"reserved": False, "need": 0.0, "reason": "free"}

    async with AsyncSessionLocal() as session:
        if task_id:
            hit = await _find_record(session, tid, task_id, RESERVE_TYPE)
            if hit:
                return {"reserved": False, "duplicate": True,
                        "consume_minutes": _minutes(hit.consume_minutes)}
        sub = await _subscription(session, tid)
        if not sub:
            raise QuotaError("当前租户没有有效订阅，请先购买套餐")
        if sub.expire_at and sub.expire_at < datetime.utcnow():
            raise QuotaError(f"订阅已过期（{sub.expire_at:%Y-%m-%d}）")
        remain = _minutes(sub.remaining_render_minutes)
        if remain + 1e-9 < need:
            raise QuotaError(f"渲染时长不足：需要 {need:g} 分钟，剩余 {remain:g} 分钟")

        sub.remaining_render_minutes = round(remain - need, 2)
        session.add(BillingRecord(
            tenant_id=tid,
            task_id=task_id or "",
            consume_type=RESERVE_TYPE,
            consume_minutes=need,
            consume_gb=0.0,
            remark=(remark or "渲染预扣")[:200],
        ))
        await session.commit()
        return {"reserved": True, "duplicate": False, "consume_minutes": need,
                "remaining": sub.remaining_render_minutes}


async def settle_render_minutes(tenant_id, task_id: str, actual_minutes: float,
                                remark: str = "") -> dict:
    """任务成功后按实际用量结算：把「预扣」和「实际」的差额补上或退回。"""
    tid = _tenant_int(tenant_id)
    actual = _minutes(actual_minutes)

    async with AsyncSessionLocal() as session:
        if task_id and await _find_record(session, tid, task_id, SETTLE_TYPE):
            return {"settled": False, "duplicate": True}

        reserved = 0.0
        if task_id:
            r = await _find_record(session, tid, task_id, RESERVE_TYPE)
            if r:
                reserved = _minutes(r.consume_minutes)

        sub = await _subscription(session, tid)
        if not sub:
            raise QuotaError("当前租户没有有效订阅，无法结算渲染时长")
        remain = _minutes(sub.remaining_render_minutes)
        delta = round(actual - reserved, 2)   # >0 补扣，<0 退回
        if delta > 0:
            delta = min(delta, remain)        # 不能把额度扣成负数
        sub.remaining_render_minutes = round(remain - delta, 2)
        session.add(BillingRecord(
            tenant_id=tid,
            task_id=task_id or "",
            consume_type=SETTLE_TYPE,
            consume_minutes=actual,
            consume_gb=0.0,
            remark=(remark or "短剧渲染结算")[:200],
        ))
        if delta:
            # 记账要对得上：预扣 8、实际 5，必须留一条 -3 的调整，否则流水加总等于 8 而不是 5
            session.add(BillingRecord(
                tenant_id=tid,
                task_id=task_id or "",
                consume_type=ADJUST_TYPE,
                consume_minutes=delta,
                consume_gb=0.0,
                remark=(f"结算调整：实际 {actual:g}，预扣 {reserved:g}")[:200],
            ))
        await session.commit()
        return {"settled": True, "duplicate": False, "actual": actual, "reserved": reserved,
                "delta": delta, "remaining": sub.remaining_render_minutes}


async def release_render_minutes(tenant_id, task_id: str, reason: str = "") -> dict:
    """任务失败 / 超时回收时退还预扣额度。

    已结算的任务不退还（钱已经按实际用量扣了），避免「跑成功又退款」。
    租户缺失（老任务 tenant_id 为 NULL）直接跳过：那种任务本来就没预扣过。
    """
    try:
        tid = _tenant_int(tenant_id)
    except QuotaError:
        return {"released": False, "reason": "bad_tenant"}

    async with AsyncSessionLocal() as session:
        if not task_id:
            return {"released": False, "reason": "no_task_id"}
        if await _find_record(session, tid, task_id, SETTLE_TYPE):
            return {"released": False, "reason": "already_settled"}
        if await _find_record(session, tid, task_id, REFUND_TYPE):
            return {"released": False, "duplicate": True}
        r = await _find_record(session, tid, task_id, RESERVE_TYPE)
        if not r:
            return {"released": False, "reason": "no_reservation"}

        reserved = _minutes(r.consume_minutes)
        sub = await _subscription(session, tid)
        if not sub:
            return {"released": False, "reason": "no_subscription"}
        sub.remaining_render_minutes = round(_minutes(sub.remaining_render_minutes) + reserved, 2)
        session.add(BillingRecord(
            tenant_id=tid,
            task_id=task_id,
            consume_type=REFUND_TYPE,
            consume_minutes=-reserved,
            consume_gb=0.0,
            remark=(reason or "渲染失败退还")[:200],
        ))
        await session.commit()
        return {"released": True, "released_minutes": reserved,
                "remaining": sub.remaining_render_minutes}


# ---------------------------------------------------------------------------
# 云端秒数计费（meter="cloud"）
#
# 为什么单独一套：云端按秒计费且成本高一个数量级，用户必须在套餐之外买秒数，
# 或用套餐自带的那几十秒。两套计量互不相通，避免「用分钟额度跑云端」这种倒贴路径。
# 幂等规则与分钟计量一致，靠 (task_id, consume_type) 判断，Celery 重试不重复扣。
# ---------------------------------------------------------------------------
async def _cloud_sub(session, tid: int):
    sub = await _subscription(session, tid)
    if not sub:
        raise QuotaError("当前租户没有有效订阅，请先购买套餐")
    if sub.expire_at and sub.expire_at < datetime.utcnow():
        raise QuotaError(f"订阅已过期（{sub.expire_at:%Y-%m-%d}）")
    return sub


def _seconds(v) -> float:
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


async def reserve_cloud_seconds(tenant_id, task_id: str, seconds: float, remark: str = "") -> dict:
    """提交云端出片前预扣秒数。不足抛 QuotaError（路由层转 400，提示去买秒数）。"""
    tid = _tenant_int(tenant_id)
    need = _seconds(seconds)
    if need <= 0:
        return {"reserved": False, "need": 0.0, "reason": "free"}

    async with AsyncSessionLocal() as session:
        if task_id and await _find_record(session, tid, task_id, CLOUD_RESERVE_TYPE):
            return {"reserved": False, "duplicate": True}
        sub = await _cloud_sub(session, tid)
        remain = _seconds(sub.remaining_cloud_seconds)
        if remain + 1e-9 < need:
            from src.config import settings

            raise QuotaError(
                f"云端出片秒数不足：需要 {need:g} 秒，剩余 {remain:g} 秒。"
                "云端按秒单独计价，可用 POST /api/v1/billing/cloud-seconds/buy 购买，"
                f"售价 {settings.CLOUD_PRICE_PER_SEC:g} 元/秒"
            )
        sub.remaining_cloud_seconds = round(remain - need, 2)
        session.add(BillingRecord(
            tenant_id=tid, task_id=task_id or "",
            consume_type=CLOUD_RESERVE_TYPE, consume_minutes=0.0, consume_seconds=need,
            remark=(remark or "云端出片预扣")[:200],
        ))
        await session.commit()
        return {"reserved": True, "duplicate": False, "consume_seconds": need,
                "remaining": sub.remaining_cloud_seconds}


async def settle_cloud_seconds(tenant_id, task_id: str, actual_seconds: float,
                               remark: str = "") -> dict:
    """成功后按实际成片秒数结算：预扣与实际差额多退少补。"""
    tid = _tenant_int(tenant_id)
    actual = _seconds(actual_seconds)

    async with AsyncSessionLocal() as session:
        if task_id and await _find_record(session, tid, task_id, CLOUD_SETTLE_TYPE):
            return {"settled": False, "duplicate": True}
        reserved = 0.0
        if task_id:
            r = await _find_record(session, tid, task_id, CLOUD_RESERVE_TYPE)
            if r:
                reserved = _seconds(r.consume_seconds)

        sub = await _subscription(session, tid)
        if not sub:
            raise QuotaError("当前租户没有有效订阅，无法结算云端秒数")
        remain = _seconds(sub.remaining_cloud_seconds)
        delta = round(actual - reserved, 2)
        if delta > 0:
            delta = min(delta, remain)
        sub.remaining_cloud_seconds = round(remain - delta, 2)
        session.add(BillingRecord(
            tenant_id=tid, task_id=task_id or "",
            consume_type=CLOUD_SETTLE_TYPE, consume_minutes=0.0, consume_seconds=actual,
            remark=(remark or "云端出片结算")[:200],
        ))
        if delta:
            session.add(BillingRecord(
                tenant_id=tid, task_id=task_id or "",
                consume_type=CLOUD_ADJUST_TYPE, consume_minutes=0.0, consume_seconds=delta,
                remark=(f"云端结算调整：实际 {actual:g}，预扣 {reserved:g}")[:200],
            ))
        await session.commit()
        return {"settled": True, "duplicate": False, "actual": actual, "reserved": reserved,
                "delta": delta, "remaining": sub.remaining_cloud_seconds}


async def release_cloud_seconds(tenant_id, task_id: str, reason: str = "") -> dict:
    """云端出片失败/超时：退还预扣秒数。已结算的不退。"""
    try:
        tid = _tenant_int(tenant_id)
    except QuotaError:
        return {"released": False, "reason": "bad_tenant"}
    async with AsyncSessionLocal() as session:
        if not task_id:
            return {"released": False, "reason": "no_task_id"}
        if await _find_record(session, tid, task_id, CLOUD_SETTLE_TYPE):
            return {"released": False, "reason": "already_settled"}
        if await _find_record(session, tid, task_id, CLOUD_REFUND_TYPE):
            return {"released": False, "duplicate": True}
        r = await _find_record(session, tid, task_id, CLOUD_RESERVE_TYPE)
        if not r:
            return {"released": False, "reason": "no_reservation"}
        reserved = _seconds(r.consume_seconds)
        sub = await _subscription(session, tid)
        if not sub:
            return {"released": False, "reason": "no_subscription"}
        sub.remaining_cloud_seconds = round(_seconds(sub.remaining_cloud_seconds) + reserved, 2)
        session.add(BillingRecord(
            tenant_id=tid, task_id=task_id,
            consume_type=CLOUD_REFUND_TYPE, consume_minutes=0.0, consume_seconds=-reserved,
            remark=(reason or "云端出片失败退还")[:200],
        ))
        await session.commit()
        return {"released": True, "released_seconds": reserved,
                "remaining": sub.remaining_cloud_seconds}


async def add_cloud_seconds(tenant_id, seconds: float, remark: str = "", db=None) -> dict:
    """发放/购买云端秒数（套餐开通、充值、购买都走这里，只加不扣）。"""
    tid = _tenant_int(tenant_id)
    add = _seconds(seconds)

    async def _run(session):
        sub = await _subscription(session, tid)
        if not sub:
            sub = UserSubscription(tenant_id=tid, remaining_render_minutes=0.0,
                                   remaining_cloud_seconds=0.0)
            session.add(sub)
            await session.flush()
        sub.remaining_cloud_seconds = round(_seconds(sub.remaining_cloud_seconds) + add, 2)
        session.add(BillingRecord(
            tenant_id=tid, task_id="", consume_type="cloud_grant",
            consume_minutes=0.0, consume_seconds=add,
            remark=(remark or "云端秒数发放")[:200],
        ))
        await session.commit()
        return {"added": add, "remaining": sub.remaining_cloud_seconds}

    if db is not None:
        return await _run(db)
    async with AsyncSessionLocal() as session:
        return await _run(session)


async def reserve_for_meter(tenant_id, task_id: str, meter: str, amount: float, remark: str = "") -> dict:
    if meter == METER_CLOUD:
        return await reserve_cloud_seconds(tenant_id, task_id, amount, remark)
    return await reserve_render_minutes(tenant_id, task_id, amount, remark)


async def settle_for_meter(tenant_id, task_id: str, meter: str, amount: float, remark: str = "") -> dict:
    if meter == METER_CLOUD:
        return await settle_cloud_seconds(tenant_id, task_id, amount, remark)
    return await settle_render_minutes(tenant_id, task_id, amount, remark)


async def release_for_meter(tenant_id, task_id: str, meter: str, reason: str = "") -> dict:
    if meter == METER_CLOUD:
        return await release_cloud_seconds(tenant_id, task_id, reason)
    return await release_render_minutes(tenant_id, task_id, reason)


async def billing_snapshot(tenant_id) -> dict:
    """当前租户的额度与记账快照（预扣合计 / 已结算合计 / 已退还合计）。"""
    tid = _tenant_int(tenant_id)
    async with AsyncSessionLocal() as session:
        sub = await _subscription(session, tid)
        rows = (
            await session.execute(select(BillingRecord).where(BillingRecord.tenant_id == tid))
        ).scalars().all()
    by_type: dict[str, float] = {}
    by_type_seconds: dict[str, float] = {}
    for r in rows:
        t = r.consume_type or "?"
        by_type[t] = round(by_type.get(t, 0.0) + _minutes(r.consume_minutes), 2)
        if (r.consume_type or "").startswith("cloud"):
            by_type_seconds[t] = round(by_type_seconds.get(t, 0.0) + _seconds(r.consume_seconds), 2)
    # 真实消费 = 预扣 + 结算调整 - 退还。对账时只用这个数，别直接拿 render 加总：
    # 预扣在 reserve 那一刻就扣了额度，render 只是「实际用量」的信息记录。
    consumed = round(by_type.get(RESERVE_TYPE, 0.0) + by_type.get(ADJUST_TYPE, 0.0)
                     + by_type.get(REFUND_TYPE, 0.0), 2)
    consumed_sec = round(by_type_seconds.get(CLOUD_RESERVE_TYPE, 0.0)
                         + by_type_seconds.get(CLOUD_ADJUST_TYPE, 0.0)
                         + by_type_seconds.get(CLOUD_REFUND_TYPE, 0.0), 2)
    return {
        "tenant_id": tid,
        "remaining": _minutes(sub.remaining_render_minutes) if sub else 0.0,
        "remaining_cloud_seconds": _seconds(sub.remaining_cloud_seconds) if sub else 0.0,
        "by_type": by_type,
        "by_type_seconds": by_type_seconds,
        "consumed_minutes": consumed,
        "consumed_cloud_seconds": consumed_sec,
        "records": len(rows),
    }
