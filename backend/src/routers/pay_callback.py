import json
import time
import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from src.config import settings
from src.core.payment import (
    credit_recharge_order,
    decrypt_wxpay_resource,
    verify_alipay_sign,
    verify_wxpay_signature,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["支付回调"])


@router.post("/wxpay/callback")
async def wxpay_callback(request: Request):
    """微信支付 v3 异步通知。未配置平台证书或 APIv3 Key 时拒绝处理。"""
    if not (settings.WX_PLATFORM_CERT_PATH and settings.WX_API_V3_KEY):
        raise HTTPException(status_code=503, detail="微信支付回调未配置")

    # ★ 重放窗口: 时间戳偏离 5 分钟直接拒(签名为真但请求被抓包重放)
    _ts = request.headers.get("Wechatpay-Timestamp", "")
    try:
        if abs(time.time() - int(_ts)) > 300:
            return JSONResponse({"code": "FAIL", "message": "timestamp expired"}, status_code=401)
    except (ValueError, TypeError):
        return JSONResponse({"code": "FAIL", "message": "bad timestamp"}, status_code=401)

    body = (await request.body()).decode("utf-8")
    ok = verify_wxpay_signature(
        timestamp=request.headers.get("Wechatpay-Timestamp", ""),
        nonce=request.headers.get("Wechatpay-Nonce", ""),
        body=body,
        signature=request.headers.get("Wechatpay-Signature", ""),
        cert_path=settings.WX_PLATFORM_CERT_PATH,
    )
    if not ok:
        return JSONResponse({"code": "FAIL", "message": "签名校验失败"}, status_code=401)

    try:
        payload = json.loads(body)
        resource = decrypt_wxpay_resource(payload["resource"], settings.WX_API_V3_KEY)
        _amt_node = resource.get("amount") or {}
        if _amt_node.get("total") is None:
            logger.error("微信回调缺 amount.total, resource keys=%s", list(resource.keys()))
            return JSONResponse({"code": "FAIL", "message": "报文缺金额字段"}, status_code=400)
    except Exception as exc:  # noqa: BLE001
        logger.warning("微信支付回调解密失败: %s", exc)
        return JSONResponse({"code": "FAIL", "message": "报文解密失败"}, status_code=400)

    if resource.get("trade_state") != "SUCCESS":
        return {"code": "SUCCESS", "message": "非成功状态，忽略"}

    success = await credit_recharge_order(
        order_no=resource.get("out_trade_no", ""),
        amount=int((resource.get("amount") or {}).get("total") or 0) / 100,
        pay_method="wxpay",
    )
    if not success:
        return JSONResponse({"code": "FAIL", "message": "订单不存在或金额不一致"}, status_code=400)
    return {"code": "SUCCESS", "message": "成功"}


@router.post("/alipay/callback")
async def alipay_callback(request: Request):
    """支付宝异步通知。未配置应用公钥时拒绝处理。"""
    if not (settings.ALIPAY_PUBLIC_KEY and settings.ALIPAY_APP_ID):
        raise HTTPException(status_code=503, detail="支付宝回调未配置")

    form = await request.form()
    params = {k: str(v) for k, v in form.items()}
    if not verify_alipay_sign(params, settings.ALIPAY_PUBLIC_KEY):
        logger.warning("支付宝回调验签失败 order=%s", params.get("out_trade_no"))
        return PlainTextResponse("failure", status_code=401)

    if params.get("app_id") != settings.ALIPAY_APP_ID:
        return PlainTextResponse("failure", status_code=400)
    if params.get("trade_status") not in {"TRADE_SUCCESS", "TRADE_FINISHED"}:
        return PlainTextResponse("success")

    success = await credit_recharge_order(
        order_no=params.get("out_trade_no", ""),
        amount=float(params.get("total_amount", "0") or 0),
        pay_method="alipay",
    )
    if not success:
        return PlainTextResponse("failure", status_code=400)
    return PlainTextResponse("success")
