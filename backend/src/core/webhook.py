"""Webhook 事件投递核心（P1-2）。

对外只暴露：
  - EVENT_TYPES：支持的事件类型
  - dispatch(tenant_id, event_type, payload)：匹配订阅并异步投递，绝不抛异常影响主流程

投递安全：
  - 每次投递生成 HMAC-SHA256 签名，第三方用同一 secret 验签；
  - 失败在本次任务内重试 2 次（退避 1s / 2s），仍失败则标记 failed 并落投递记录；
  - 任意异常都被吞掉，只写 delivery.error，不阻断出片主链路。
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
from datetime import datetime

import httpx
from sqlalchemy import select

from src.db.database import AsyncSessionLocal
from src.models.webhook import WebhookDelivery, WebhookSubscription

logger = logging.getLogger(__name__)

EVENT_TYPES = ["shot.ready", "shot.failed", "batch.done", "agent.done"]

_TIMEOUT = 8.0
_MAX_ATTEMPTS = 3  # 首次 + 重试 2 次
_RETRY_BACKOFF = (1.0, 2.0)


def sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _body(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")


async def _post(sub: WebhookSubscription, event_type: str, body: bytes, body_sign: str) -> int:
    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Event": event_type,
        "X-Webhook-Timestamp": str(int(datetime.utcnow().timestamp())),
        "X-Webhook-Signature": f"sha256={body_sign}",
    }
    if sub.headers and isinstance(sub.headers, dict):
        headers.update({str(k): str(v) for k, v in sub.headers.items()})
    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=False) as client:
        resp = await client.post(sub.url, content=body, headers=headers)
    return resp.status_code


async def _deliver_one(sess, sub: WebhookSubscription, event_type: str, payload: dict) -> None:
    body = _body(payload)
    body_sign = sign(sub.secret or "", body)

    delivery = WebhookDelivery(
        subscription_id=sub.id, tenant_id=sub.tenant_id, event_type=event_type,
        payload=payload, status=WebhookDelivery.STATUS_PENDING, attempts=0,
    )
    sess.add(delivery)
    await sess.commit()
    await sess.refresh(delivery)

    last_err = ""
    last_code = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        delivery.attempts = attempt
        try:
            last_code = await _post(sub, event_type, body, body_sign)
            if 200 <= last_code < 300:
                delivery.status = WebhookDelivery.STATUS_SUCCESS
                delivery.response_code = last_code
                delivery.delivered_at = datetime.utcnow()
                delivery.error = ""
                sub.last_triggered_at = datetime.utcnow()
                sub.fail_count = 0
                await sess.commit()
                return
            last_err = f"HTTP {last_code}"
        except Exception as exc:  # noqa: BLE001 —— 投递失败必须落记录，不外抛
            last_err = str(exc)[:300]
            last_code = None
        if attempt < _MAX_ATTEMPTS:
            delivery.status = WebhookDelivery.STATUS_RETRYING
            delivery.error = last_err
            await sess.commit()
            await asyncio.sleep(_RETRY_BACKOFF[attempt - 1])

    delivery.status = WebhookDelivery.STATUS_FAILED
    delivery.response_code = last_code
    delivery.error = last_err
    sub.fail_count = int(sub.fail_count or 0) + 1
    await sess.commit()


async def dispatch(tenant_id: int, event_type: str, payload: dict) -> None:
    """匹配该租户 active 订阅并投递。任何异常不外抛。"""
    if event_type not in EVENT_TYPES:
        return
    try:
        async with AsyncSessionLocal() as sess:
            subs = (await sess.execute(
                select(WebhookSubscription).where(
                    WebhookSubscription.tenant_id == tenant_id,
                    WebhookSubscription.status == WebhookSubscription.STATUS_ACTIVE,
                )
            )).scalars().all()
            for sub in subs:
                events = sub.events if isinstance(sub.events, list) else []
                if events and event_type not in events:
                    continue
                with contextlib.suppress(Exception):
                    await _deliver_one(sess, sub, event_type, payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[webhook] dispatch 异常 tenant=%s event=%s: %s", tenant_id, event_type, exc)
