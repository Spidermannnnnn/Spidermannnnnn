# -*- coding: utf-8 -*-
"""公共依赖 —— dev 口子闸门 / 权限快捷方式"""
from fastapi import HTTPException
from src.config import settings


async def dev_only():
    """非开发态让口子**物理隐身**: 回 404 而不是 403.

    为啥 404 不 403: 扫端口的连"这儿曾经有过一个 mock-pay"都摸不着.
    三把钥匙缺一不可 —— DEV_MODE + PAY_MOCK_ENABLED + 非 production
    (就是 Settings.DEV_UNLOCKED 那个 property).
    """
    if not settings.DEV_UNLOCKED:
        raise HTTPException(status_code=404, detail="Not Found")
    return True


def dev_token_guard(x_dev_token: str | None) -> None:
    """mock-pay / dev-sim 第二道: token 对不上 401."""
    import hmac
    token = settings.DEV_TOKEN or ""
    if token and not hmac.compare_digest(x_dev_token or "", token):
        raise HTTPException(status_code=401, detail="dev token 不对")


def mock_gate() -> None:
    """第三道: 支付通道必须是 mock, 不然不许模拟到账."""
    if not settings.PAY_MOCK_ENABLED:
        raise HTTPException(status_code=403, detail="模拟支付在当前环境已关闭")
    if (settings.PAY_PROVIDER or "mock").lower() != "mock":
        raise HTTPException(status_code=403, detail="当前支付通道不是 mock，禁止调用模拟支付")