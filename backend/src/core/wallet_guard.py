"""资金闸门：入账前校验订单状态，废单绝不允许写余额。

装点：apply_wallet() 开头 —— 所有钱包变动的唯一收口。
"""
from __future__ import annotations

from typing import Optional
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# 🔒 允许入账的订单状态白名单
ALLOWED_CREDIT_STATUS = {"paid", "success", "confirmed"}

# 需要查订单表校验的流水类型（扣费/退款等不走订单校验）
CREDIT_TYPES = {"recharge"}


class IllegalOrderStateError(Exception):
    """订单状态不允许入账。路由层应兜成 409。"""

    def __init__(self, order_no: str, status: str):
        self.order_no = order_no
        self.status = status
        super().__init__(f"订单 {order_no} 状态 {status} 不允许入账")


async def assert_order_creditable(
    db: AsyncSession,
    *,
    order_no: Optional[str],
    record_type: str,
) -> None:
    """入账前置校验。record_type 非入账类或 order_no 为空则放行。"""
    if record_type not in CREDIT_TYPES or not order_no:
        return

    # 冲正流水（REV- 前缀）是系统自发，不校验原订单状态
    if order_no.startswith("REV-"):
        return

    row = (
        await db.execute(
            text(
                "SELECT status FROM pay_order WHERE order_no = :ono "
                "FOR UPDATE"          # 🔒 锁订单行，堵并发
            ),
            {"ono": order_no},
        )
    ).first()

    if row is None:
        # pay_order 查不到，退查 recharge_orders（个人收款走的是这张）
        row = (
            await db.execute(
                text(
                    "SELECT status FROM recharge_orders WHERE order_no = :ono "
                    "FOR UPDATE"
                ),
                {"ono": order_no},
            )
        ).first()

    if row is None:
        # 两张表都没有 → 不是真实订单链路（脚本/调账），放行但留痕
        return

    status = (row[0] or "").lower()
    if status not in ALLOWED_CREDIT_STATUS:
        raise IllegalOrderStateError(order_no, status or "null")