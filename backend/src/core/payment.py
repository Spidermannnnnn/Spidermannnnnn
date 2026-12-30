"""支付回调验签与入账。

- 支付宝：RSA2(SHA256withRSA) 验签
- 微信支付 v3：平台证书验签 + APIv3 Key 解密
- 入账：按订单号幂等更新订单并写钱包流水
"""
from decimal import Decimal  # noqa: F401  (保留备查)
import logging
import base64
import json
from datetime import datetime, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy import update as sa_update

from src.core.money import q2
from src.core.wallet_service import credit_recharge
from src.core.wallet_service import is_sandbox_channel
from src.db.database import AsyncSessionLocal
from src.models.recharge_order import RechargeOrder

logger = logging.getLogger(__name__)


def _load_public_key(value: str):
    value = (value or "").strip().replace("\\n", "\n")
    if not value:
        raise ValueError("公钥为空")
    if "BEGIN" not in value:
        body = "\n".join(value[i : i + 64] for i in range(0, len(value), 64))
        value = f"-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----"
    return serialization.load_pem_public_key(value.encode())


def verify_alipay_sign(params: dict, public_key: str) -> bool:
    """校验支付宝异步通知签名（RSA2）。"""
    sign = params.get("sign")
    if not sign:
        return False
    content = "&".join(
        f"{k}={v}"
        for k, v in sorted(params.items())
        if k not in ("sign", "sign_type") and v not in (None, "")
    )
    try:
        key = _load_public_key(public_key)
        key.verify(
            base64.b64decode(sign),
            content.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def _load_wxpay_platform_key(cert_path: str):
    pem = Path(cert_path).read_text(encoding="utf-8")
    cert = x509.load_pem_x509_certificate(pem.encode())
    return cert.public_key()


def verify_wxpay_signature(
    timestamp: str,
    nonce: str,
    body: str,
    signature: str,
    cert_path: str,
) -> bool:
    """校验微信支付 v3 回调签名。"""
    if not (timestamp and nonce and body and signature and cert_path):
        return False
    message = f"{timestamp}\n{nonce}\n{body}\n".encode("utf-8")
    try:
        _load_wxpay_platform_key(cert_path).verify(
            base64.b64decode(signature),
            message,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def decrypt_wxpay_resource(resource: dict, api_v3_key: str) -> dict:
    """解密微信支付 v3 回调中的 resource 密文。"""
    nonce = resource.get("nonce", "").encode("utf-8")
    associated_data = (resource.get("associated_data") or "").encode("utf-8")
    ciphertext = base64.b64decode(resource.get("ciphertext", ""))
    plaintext = AESGCM(api_v3_key.encode("utf-8")).decrypt(nonce, ciphertext, associated_data)
    return json.loads(plaintext.decode("utf-8"))


async def credit_recharge_order(order_no: str, amount: float, pay_method: str, channel_txn_id: str | None = None) -> bool:
    """按订单号幂等入账，返回是否处理成功。

    ★ 并发安全: 用原子条件更新抢占订单状态, 只有 pending 能被改成 success。
      旧实现是 SELECT 判 status 再 UPDATE, 之间存在竞态窗口,
      并发重放(微信重试 + 攻击者同时打)会两次 credit_recharge 造成双花。
    """
    if not order_no or amount <= 0:
        return False
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            sa_update(RechargeOrder)
            .where(RechargeOrder.order_no == order_no,
                   RechargeOrder.status == "pending")
            .values(status="success", pay_method=pay_method,
                    pay_time=datetime.now(timezone.utc),
                    channel_txn_id=channel_txn_id)
        )
        if res.rowcount == 0:
            # 要么订单不存在, 要么已被别的请求抢先处理
            cur = await db.scalar(
                select(RechargeOrder.status).where(RechargeOrder.order_no == order_no)
            )
            if cur != "success": return False
            _o = await db.execute(select(RechargeOrder.amount).where(RechargeOrder.order_no == order_no)).first()
            if _o and q2(_o[0]) != q2(amount):
                logger.warning("金额篡改(订单已完结) order=%s order_amt=%s callback_amt=%s", order_no, _o[0], amount)
                return False
            return True

        # 抢占成功, 此时才入账(金额放在抢占后比, 避免并发下读到旧值)
        order = await db.scalar(
            select(RechargeOrder).where(RechargeOrder.order_no == order_no)
        )
        if q2(order.amount) != q2(amount):
            await db.rollback()      # 金额不符: 连抢占一起回滚
            return False

        await credit_recharge(
            db, tenant_id=order.tenant_id, user_id=order.user_id,
            amount=order.amount, order_no=order.order_no,
            remark="支付回调自动到账",
            is_sandbox=is_sandbox_channel(),
        )
        try:
            await db.commit()
        except IntegrityError as e:
            # uk_recharge_channel_txn 撞了: 同一渠道单号已被别的请求入过账
            await db.rollback()
            logger.warning(
                "渠道单号重复入账已拦截 order=%s txn=%s: %s",
                order_no, channel_txn_id, e,
            )
            return True   # 幂等成功, 别让渠道重试打爆报警
        return True
