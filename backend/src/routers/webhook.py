"""Webhook 订阅管理路由（P1-2，/api/v1/webhooks）。

管理端走登录 JWT；第三方接收方按订阅 URL 验签。
  GET    /                 订阅列表
  POST   /                 创建订阅（返回完整 secret，仅此一次）
  PUT    /{id}             更新订阅 / 轮换 secret
  DELETE /{id}             删除订阅
  GET    /{id}/deliveries  投递记录
"""
from __future__ import annotations

import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from src.core.auth import get_current_user
from src.core.billing import tenant_of
from src.core.webhook import EVENT_TYPES
from src.db.database import AsyncSessionLocal
from src.models.webhook import WebhookDelivery, WebhookSubscription

router = APIRouter(prefix="/api/v1/webhooks", tags=["Webhook 事件回调"])


class SubIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=1, max_length=1024)
    events: list[str] = Field(default_factory=list)
    headers: dict = Field(default_factory=dict)


class SubPatch(BaseModel):
    name: str | None = None
    url: str | None = None
    events: list[str] | None = None
    headers: dict | None = None
    status: str | None = None
    rotate_secret: bool = False


def _validate(url: str, events: list[str]) -> None:
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(status_code=400, detail="回调 URL 必须以 http:// 或 https:// 开头")
    bad = [e for e in events if e not in EVENT_TYPES]
    if bad:
        raise HTTPException(status_code=400, detail=f"不支持的事件类型：{', '.join(bad)}")


def _sub_dict(s: WebhookSubscription, full_secret: bool = False) -> dict:
    return {
        "id": s.id, "tenant_id": s.tenant_id, "name": s.name, "url": s.url,
        "events": s.events or [], "headers": s.headers or {},
        "status": s.status, "fail_count": s.fail_count,
        "secret": s.secret if full_secret else (s.secret or "")[:8],
        "secret_preview": (s.secret or "")[:8],
        "last_triggered_at": str(s.last_triggered_at) if s.last_triggered_at else None,
        "created_at": str(s.created_at),
    }


async def _load(sess, sub_id: int, tenant_id: int) -> WebhookSubscription:
    s = await sess.get(WebhookSubscription, sub_id)
    if not s or int(s.tenant_id) != int(tenant_id):
        raise HTTPException(status_code=404, detail="订阅不存在")
    return s


@router.get("")
async def list_subs(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    user=Depends(get_current_user),
):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        stmt = select(WebhookSubscription).where(WebhookSubscription.tenant_id == tenant_id)
        total = await sess.scalar(select(func.count()).select_from(stmt.subquery()))
        res = await sess.execute(stmt.order_by(desc(WebhookSubscription.id)).offset((page - 1) * size).limit(size))
        return {"list": [_sub_dict(s) for s in res.scalars().all()], "total": total, "page": page, "size": size}


@router.post("")
async def create_sub(payload: SubIn, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    _validate(payload.url, payload.events)
    async with AsyncSessionLocal() as sess:
        sub = WebhookSubscription(
            tenant_id=tenant_id, user_id=user.id, name=payload.name, url=payload.url,
            events=payload.events, headers=payload.headers,
            secret=secrets.token_urlsafe(32), status=WebhookSubscription.STATUS_ACTIVE,
        )
        sess.add(sub)
        await sess.commit()
        await sess.refresh(sub)
        return _sub_dict(sub, full_secret=True)


@router.put("/{sub_id}")
async def update_sub(sub_id: int, payload: SubPatch, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        sub = await _load(sess, sub_id, tenant_id)
        if payload.url is not None or payload.events is not None:
            _validate(payload.url or sub.url, payload.events if payload.events is not None else (sub.events or []))
        for k in ("name", "url", "events", "headers", "status"):
            v = getattr(payload, k)
            if v is not None:
                setattr(sub, k, v)
        if payload.rotate_secret:
            sub.secret = secrets.token_urlsafe(32)
        await sess.commit()
        await sess.refresh(sub)
        return _sub_dict(sub, full_secret=payload.rotate_secret)


@router.delete("/{sub_id}")
async def delete_sub(sub_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        sub = await _load(sess, sub_id, tenant_id)
        await sess.delete(sub)
        await sess.commit()
        return {"ok": True}


@router.get("/{sub_id}/deliveries")
async def list_deliveries(
    sub_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    user=Depends(get_current_user),
):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        sub = await _load(sess, sub_id, tenant_id)
        stmt = select(WebhookDelivery).where(
            WebhookDelivery.subscription_id == sub.id,
            WebhookDelivery.tenant_id == tenant_id,
        )
        total = await sess.scalar(select(func.count()).select_from(stmt.subquery()))
        res = await sess.execute(stmt.order_by(desc(WebhookDelivery.id)).offset((page - 1) * size).limit(size))
        rows = [{
            "id": d.id, "event_type": d.event_type, "status": d.status,
            "attempts": d.attempts, "response_code": d.response_code,
            "error": d.error or "", "payload": d.payload or {},
            "created_at": str(d.created_at), "delivered_at": str(d.delivered_at) if d.delivered_at else None,
        } for d in res.scalars().all()]
        return {"list": rows, "total": total, "page": page, "size": size}
