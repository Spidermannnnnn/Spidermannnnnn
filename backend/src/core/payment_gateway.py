"""支付下单层（与回调入账层 payment.py 配套）

支持三种通道：
- mock   ：本地沙箱，返回一个可点击的模拟支付地址，仅开发环境可用
- wxpay  ：微信支付 v3 Native 下单（返回 code_url，前端渲染二维码）
- alipay ：支付宝当面付 precreate（返回 qr_code）

设计原则：配置缺失时不静默失败，而是抛 PaymentConfigError 并在接口里返回 503，
        并把「缺哪个环境变量」写进 detail，避免用户对着一句「支付失败」无从下手。
"""
import base64
import json
import time
import uuid
from pathlib import Path

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from src.core.money import q2
from src.config import settings

SUPPORTED = ("mock", "wxpay", "alipay")


class PaymentConfigError(Exception):
    """支付通道配置不完整"""


class PaymentGatewayError(Exception):
    """支付网关调用失败"""


def mock_enabled() -> bool:
    """模拟支付只允许在非生产环境开启。"""
    return bool(settings.PAY_MOCK_ENABLED) and not settings.is_production


def current_provider() -> str:
    provider = (settings.PAY_PROVIDER or "mock").strip().lower()
    if provider not in SUPPORTED:
        raise PaymentConfigError(f"PAY_PROVIDER 不支持：{provider}，可选 {', '.join(SUPPORTED)}")
    return provider


def _load_wx_private_key():
    """读取商户 API 私钥（apiclient_key.pem）。"""
    if not settings.WX_PRIVATE_KEY_PATH:
        raise PaymentConfigError("缺少 WX_PRIVATE_KEY_PATH（微信商户 API 私钥 apiclient_key.pem 路径）")
    path = Path(settings.WX_PRIVATE_KEY_PATH)
    if not path.exists():
        raise PaymentConfigError(f"微信商户私钥文件不存在：{path}")
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def _wx_authorization(method: str, path: str, body: str) -> str:
    """生成微信支付 v3 的 Authorization 头（WECHATPAY2-SHA256-RSA2048）。"""
    for field, name in (
        (settings.WX_MCHID, "WX_MCHID"),
        (settings.WX_SERIAL_NO, "WX_SERIAL_NO"),
        (settings.WX_APPID, "WX_APPID"),
    ):
        if not field:
            raise PaymentConfigError(f"缺少 {name}（微信支付商户参数）")

    key = _load_wx_private_key()
    timestamp = str(int(time.time()))
    nonce = uuid.uuid4().hex
    message = f"{method}\n{path}\n{timestamp}\n{nonce}\n{body}\n".encode("utf-8")
    signature = base64.b64encode(key.sign(message, padding.PKCS1v15(), hashes.SHA256())).decode()
    return (
        'WECHATPAY2-SHA256-RSA2048 '
        f'mchid="{settings.WX_MCHID}",nonce_str="{nonce}",signature="{signature}",'
        f'timestamp="{timestamp}",serial_no="{settings.WX_SERIAL_NO}"'
    )


async def _create_wxpay(order_no: str, amount: float, description: str) -> dict:
    if not settings.WX_NOTIFY_URL:
        raise PaymentConfigError("缺少 WX_NOTIFY_URL（微信支付异步通知地址，必须公网可达）")

    path = "/v3/pay/transactions/native"
    payload = {
        "appid": settings.WX_APPID,
        "mchid": settings.WX_MCHID,
        "description": (description or "短剧服务充值")[:40],
        "out_trade_no": order_no,
        "notify_url": settings.WX_NOTIFY_URL,
        # 元 → 分：走 Decimal 精确换算，避免 float(100.1)*100 = 10009.999… 之类的误差
        "amount": {"total": int(q2(amount) * 100), "currency": "CNY"},
    }
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    headers = {
        "Authorization": _wx_authorization("POST", path, body),
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "ai-drama-saas/1.0",
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post("https://api.mch.weixin.qq.com" + path, content=body, headers=headers)
    except httpx.HTTPError as exc:  # noqa: BLE001
        raise PaymentGatewayError(f"微信支付下单请求失败：{exc}") from exc

    if resp.status_code != 200:
        raise PaymentGatewayError(f"微信支付下单失败 HTTP {resp.status_code}：{resp.text[:200]}")
    data = resp.json()
    return {"provider": "wxpay", "mode": "native", "code_url": data.get("code_url", "")}


def _alipay_private_key():
    value = (settings.ALIPAY_PRIVATE_KEY or "").strip().replace("\\n", "\n")
    if not value:
        raise PaymentConfigError("缺少 ALIPAY_PRIVATE_KEY（支付宝应用私钥）")
    if "BEGIN" not in value:
        body = "\n".join(value[i : i + 64] for i in range(0, len(value), 64))
        value = f"-----BEGIN RSA PRIVATE KEY-----\n{body}\n-----END RSA PRIVATE KEY-----"
    return serialization.load_pem_private_key(value.encode(), password=None)


def _alipay_sign(params: dict) -> str:
    content = "&".join(f"{k}={v}" for k, v in sorted(params.items()) if v not in (None, ""))
    signature = _alipay_private_key().sign(content.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(signature).decode()


async def _create_alipay(order_no: str, amount: float, description: str) -> dict:
    if not settings.ALIPAY_APP_ID:
        raise PaymentConfigError("缺少 ALIPAY_APP_ID（支付宝应用 ID）")

    params = {
        "app_id": settings.ALIPAY_APP_ID,
        "method": "alipay.trade.precreate",
        "format": "JSON",
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.0",
        "biz_content": json.dumps(
            {
                "out_trade_no": order_no,
                "total_amount": f"{float(amount):.2f}",
                "subject": (description or "短剧服务充值")[:128],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    }
    if settings.ALIPAY_NOTIFY_URL:
        params["notify_url"] = settings.ALIPAY_NOTIFY_URL
    params["sign"] = _alipay_sign(params)

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(settings.ALIPAY_GATEWAY, data=params)
    except httpx.HTTPError as exc:  # noqa: BLE001
        raise PaymentGatewayError(f"支付宝下单请求失败：{exc}") from exc

    text = resp.text
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise PaymentGatewayError(f"支付宝返回非 JSON：{text[:200]}") from None
    result = data.get("alipay_trade_precreate_response", {})
    if result.get("code") != "10000":
        raise PaymentGatewayError(
            f"支付宝下单失败：{result.get('code')} {result.get('sub_msg') or result.get('msg')}"
        )
    return {"provider": "alipay", "mode": "precreate", "qr_code": result.get("qr_code", "")}


async def create_payment(order_no: str, amount: float, description: str = "") -> dict:
    """按 settings.PAY_PROVIDER 下单，返回给前端的支付参数。"""
    provider = current_provider()

    if provider == "mock":
        if not mock_enabled():
            raise PaymentConfigError(
                "mock 支付通道已关闭（生产环境或 PAY_MOCK_ENABLED=false）。"
                "请把 PAY_PROVIDER 改为 wxpay / alipay 并配置对应商户参数"
            )
        return {
            "provider": "mock",
            "mode": "sandbox",
            "order_no": order_no,
            "amount": float(amount),
            "pay_url": f"/api/v1/recharge/mock-pay?order_no={order_no}",
            "tips": "本地沙箱：调用 pay_url 即视为支付成功，可用于联调充值/解锁全链路",
        }

    if provider == "wxpay":
        return await _create_wxpay(order_no, amount, description)

    return await _create_alipay(order_no, amount, description)
