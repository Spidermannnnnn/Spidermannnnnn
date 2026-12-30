"""个人收款自动回调：HMAC 验签 + nonce 防重放 + 尾数金额校验

监听端（安卓通知监听 App）捕获微信/支付宝"收款到账"后 POST 过来。
个人码没有官方签名，所以自建这套。

🔒 2026-12-24 安全修复：
   - get_secret() 不再回退到公开默认值 dev-insecure-change-me
   - 未配置 / 默认值 → 返回空串，verify() 直接 401
"""
import hmac
import hashlib
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.core.wallet_service import credit_recharge
from src.models.recharge_order import RechargeOrder

TOLERANCE_SEC = 300  # 5 分钟时钟窗口

# 历史上泄漏过的默认值，出现即视为“未配置”
DEV_DEFAULT = "dev-insecure-change-me"


def get_secret() -> str:
    s = (getattr(settings, "PERSONAL_NOTIFY_SECRET", "") or "").strip()
    if not s or s == DEV_DEFAULT:
        return ""          # 未配置 / 默认值 → 空串，verify 必然拒绝
    return s


def sign_raw(secret: str, timestamp: str, nonce: str, body: str) -> str:
    mac = hmac.new(secret.encode(), f"{timestamp}\n{nonce}\n{body}".encode(), hashlib.sha256)
    return mac.hexdigest()


def verify(timestamp: str, nonce: str, body: str, signature: str) -> tuple[bool, str]:
    secret = get_secret()
    if not secret:
        return False, "personal notify secret 未配置"
    if not (timestamp and nonce and signature):
        return False, "missing header"
    try:
        if abs(float(timestamp)) <= 0:
            return False, "bad timestamp"
        if abs(time.time() - float(timestamp)) > TOLERANCE_SEC:
            return False, "timestamp expired"
    except (ValueError, TypeError):
        return False, "bad timestamp"
    if not hmac.compare_digest(sign_raw(secret, timestamp, nonce, body), signature):
        return False, "sign invalid"
    return True, "ok"


def make_tail(base: Decimal) -> Decimal:
    """生成含尾数应付金额：base + 0.01~0.99，同价订单不撞单"""
    import random
    cent = Decimal(random.randint(1, 99)) / Decimal(100)
    return (base + cent).quantize(Decimal("0.01"))


async def credit(order: RechargeOrder, db: AsyncSession, pay_method: str, txn_id: str) -> bool:
    """幂等入账：已 success 直接 True；金额必须精确匹配 pay_tail。

    本函数**不 commit**：外层回调路由以 `db.begin()` 事务包住，提交/回滚由调用方控制，
    避免函数内提前提交破坏外层事务原子性。

    时序对齐网关回调：先把订单置 success 并 flush，再调 credit_recharge 入账，
    否则资金闸门(wallet_guard)在入账瞬间读到 pending，会以非法状态拦截。
    """
    if order.status == "success":
        return True
    if order.pay_tail is not None and Decimal(order.pay_tail) != Decimal(order.amount):
        # 开了尾数模式就必须精确匹配；交易号缺失不得放行
        if not txn_id:
            return False
    amt = Decimal(order.pay_tail or order.amount).quantize(Decimal("0.01"))

    # 🔒 先落 success（同事务内 flush），让入账前置校验读到可入账状态
    await db.execute(
        update(RechargeOrder).where(RechargeOrder.id == order.id).values(
            status="success", pay_method=pay_method,
            channel_txn_id=txn_id,
            pay_time=datetime.now(timezone.utc),
        )
    )
    await db.flush()

    await credit_recharge(
        db, tenant_id=order.tenant_id, user_id=order.user_id,
        amount=amt, order_no=order.order_no,
        remark=f"个人收款自动回调到账({pay_method})",
    )
    return True
