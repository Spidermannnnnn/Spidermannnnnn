# -*- coding: utf-8 -*-
"""公共钱包入账 / 变动服务。

收口此前散落在 7 处的「取/建钱包 → 加余额 → 写流水」重复逻辑，统一口径：
  - 金额一律 Decimal，入库 q2 到分，禁止 float 参与加减；
  - 钱包行可选 `with_for_update` 行锁，堵并发双花；
  - 流水 `balance_after` 与钱包余额同口径；
  - 本服务**不 commit / 不 rollback**：事务边界（begin / commit / rollback）
    由调用方控制，避免函数内提前提交造成的事务嵌套与原子性破坏。

调用方只需要在自己的事务/session 内调用，订单层幂等（status==success 直接返回）
仍由各入账路径自己保证。
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.money import D, q2
from src.models.wallet import Wallet
from src.models.wallet_record import WalletRecord

# 标准流水类型（业务可扩展 plan_purchase / cloud_purchase / drama_purchase / render_consume 等）。
# apply_wallet 不做白名单硬校验，类型语义由业务侧保证。
RECORD_TYPES = {"recharge", "consume", "refund", "admin_adjust", "settle"}


class InsufficientBalanceError(Exception):
    """扣减后余额不足（余额为负）。调用方据此转 400。"""

    def __init__(self, balance: Decimal, amount: Decimal):
        self.balance = balance
        self.amount = amount
        super().__init__(f"insufficient balance: balance={balance}, deduct={amount}")

def is_sandbox_channel() -> bool:
    """当前支付通道是否为沙箱/测试通道。判据与网关 fake_flags 同源。"""
    from src.core.config2 import settings
    try:
        return bool(settings.fake_flags["pay_is_fake"])
    except Exception:
        provider = (getattr(settings, "PAY_PROVIDER", "mock") or "mock").strip().lower()
        return provider in ("mock", "sandbox", "test")

def _guess_sandbox(remark: str | None) -> bool:
    """⚠️ deprecated: 仅过渡期兜底, 新代码一律取 order.is_sandbox。关键词匹配会误判。"""
    if not remark:
        return False
    s = str(remark)
    return any(k in s for k in ("沙箱", "e2e", "via-8080", "overnight", "清场", "测试"))


async def _get_or_create_wallet(
    db: AsyncSession, tenant_id: int, user_id: int, lock: bool = True
) -> Wallet:
    """取钱包；不存在则建余额 0 的新钱包。行锁由 lock 控制。"""
    stmt = select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    wallet = await db.scalar(stmt)
    if wallet is None:
        wallet = Wallet(tenant_id=tenant_id, user_id=user_id, balance=Decimal("0.00"))
        db.add(wallet)
        await db.flush()
    return wallet


async def _current_balance_from_records(db: AsyncSession, wallet_id: int) -> Decimal:
    """流水链权威余额 = 最新一条 balance_after; 无流水则 0."""
    from sqlalchemy import text
    r = await db.execute(
        text("SELECT balance_after FROM wallet_record "
             "WHERE wallet_id = :wid ORDER BY id DESC LIMIT 1"),
        {"wid": wallet_id},
    )
    row = r.first()
    return q2(row[0]) if row and row[0] is not None else D("0")


async def _set_balance_snapshot(db: AsyncSession, wallet: Wallet, value: Decimal) -> None:
    """快照回写. 触发器拦直改, 故需短暂放行; 异常路径下开关必复位."""
    from sqlalchemy import text
    await db.execute(text("SELECT wallet_allow_direct(true)"))
    try:
        wallet.balance = q2(value)
        await db.flush()
    finally:
        # 安全阀: 哪怕 flush 抛异常, 护栏也不会卡在放行态
        await db.execute(text("SELECT wallet_allow_direct(false)"))


async def _bump_cumulative(db: AsyncSession, wallet: Wallet, record_type: str, amt: Decimal) -> None:
    """累计字段累加(recharge->total_recharge). 不改余额, 故需单独放行触发器."""
    wallet = wallet if hasattr(wallet, "id") else None
    if wallet is None or amt <= 0:
        return
    col = {"recharge": "total_recharge", "consume": "total_consume"}.get(record_type)
    if col is None:
        return
    await db.execute(text("SELECT wallet_allow_direct(true)"))
    try:
        await db.execute(
            text(f"UPDATE wallet SET {col} = coalesce({col}, 0) + :a WHERE id = :wid"),
            {"a": q2(amt), "wid": wallet.id},
        )
    finally:
        await db.execute(text("SELECT wallet_allow_direct(false)"))

async def apply_wallet(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    amount: Decimal | float | str,
    record_type: str,
    order_no: str | None = None,
    remark: str | None = None,
    is_sandbox: bool | None = None,
    lock: bool = True,
    allow_negative: bool = False,
) -> Decimal:
    """通用钱包变动（可正可负），写一条流水，返回变动后余额（Decimal）。

    amount 为正 = 入账；为负 = 扣减。
    余额权威值 = wallet_record 链的 balance_after（DB 触发器强制计算），
    wallet.balance 仅为快照，不作为计算依据。
    is_sandbox: 沙箱/测试流水标记。None 时按 remark 兜底判定，
                由调用方（支付回调等明确知道真假的入口）显式传入最佳。
    """
    if not record_type or not isinstance(record_type, str):
        raise ValueError("record_type must be a non-empty string")

    amt = q2(amount)

    # 资金闸门：入账前校验订单状态，废单绝不允许写余额
    from src.core.wallet_guard import assert_order_creditable
    await assert_order_creditable(db, order_no=order_no, record_type=record_type)

    wallet = await _get_or_create_wallet(db, tenant_id, user_id, lock=lock)

    before = await _current_balance_from_records(db, wallet.id)
    new_balance = before + amt

    if new_balance < 0 and not allow_negative:
        raise InsufficientBalanceError(before, amt)

    # 沙箱判定：调用方显式传值优先；None 时按 remark 兜底（过渡期兼容）
    if is_sandbox is None:
        sandbox_flag = _guess_sandbox(remark)
    else:
        sandbox_flag = bool(is_sandbox)

    db.add(
        WalletRecord(
            tenant_id=tenant_id,
            user_id=user_id,
            wallet_id=wallet.id,
            amount=amt,
            balance_after=new_balance,   # DB 触发器会重算覆盖, 此处仅乐观值
            type=record_type,
            relate_order_no=order_no,
            remark=remark,
            is_sandbox=sandbox_flag,
        )
    )
    await db.flush()                     # 让触发器跑完, balance_after 落定
    authoritative = await _current_balance_from_records(db, wallet.id)
    await _set_balance_snapshot(db, wallet, authoritative)
    await _bump_cumulative(db, wallet, record_type, amt)
    return authoritative

async def credit_recharge(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    amount: Decimal | float | str,
    order_no: str | None = None,
    remark: str = "充值到账",
    is_sandbox: bool | None = None,
    lock: bool = True,
) -> Decimal:
    """充值入账：type=recharge，金额必须为正。返回变动后余额（Decimal）。"""
    amt = q2(amount)
    if amt <= 0:
        raise ValueError("recharge amount must be positive")
    # 订单是唯一事实源: 不读全局配置/不猜备注
    if is_sandbox is None and order_no:
        from sqlalchemy import select as _s
        from src.models.recharge_order import RechargeOrder
        _sb = await db.scalar(
            _s(RechargeOrder.is_sandbox).where(RechargeOrder.order_no == order_no)
        )
        if _sb is not None:
            is_sandbox = bool(_sb)
    return await apply_wallet(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        amount=amt,
        record_type="recharge",
        order_no=order_no,
        remark=remark,
        is_sandbox=is_sandbox,
        lock=lock,
    )

async def reverse_recharge(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    order_no: str,
    amount: Decimal | float | str,
    reason: str = "订单取消，冲正入账",
) -> Decimal:
    """充值冲正（幂等）：订单取消/失败时收回已入账金额。

    幂等键：REV-<order_no> 已写过 refund 流水则直接返回当前余额。
    """
    rev_no = f"REV-{order_no}"
    # 冲正流水沙箱标记必须跟随原单, 不能写死
    orig_sb = await db.scalar(
        select(RechargeOrder.is_sandbox).where(RechargeOrder.order_no == order_no)
    )
    exist = await db.scalar(
        select(WalletRecord.id).where(
            WalletRecord.relate_order_no == rev_no,
            WalletRecord.type == "refund",
        )
    )
    if exist:
        w = await _get_or_create_wallet(db, tenant_id, user_id, lock=False)
        return await _current_balance_from_records(db, w.id)

    return await apply_wallet(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        amount=-abs(q2(amount)),
        record_type="refund",
        order_no=rev_no,
        remark=f"{reason}（原单 {order_no}）",
        is_sandbox=bool(orig_sb),
        lock=False,
        allow_negative=True,
    )
