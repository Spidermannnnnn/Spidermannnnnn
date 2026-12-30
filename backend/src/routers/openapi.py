"""开放平台路由（P0-3）：API Key 管理 + 对外接入端点。

两组鉴权：
  - Key 管理（创建/列表/吊销）走登录 JWT（get_current_user），面向本平台用户；
  - 开放业务端点走 API Key（get_api_key），面向第三方系统 / Agent / 插件。

开放端点复用生产线既有镜头创建与入队链路（production._enqueue），额度、通道、
任务调度口径与站内一致，不另起一套计费。MCP / Plugin 扩展位见文末预留说明。
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from src.core.api_key_auth import (ApiKey, api_principal, get_api_key,
                                    hash_token, require_scope)
from src.core.auth import get_current_user
from src.core.billing import tenant_of
from src.core import model_registry
from src.core.video_provider import provider_health
from src.db.database import AsyncSessionLocal
from src.models.drama import Drama
from src.models.production import ProdAsset, ProdShot
from src.models.workflow import WorkflowBatch
from src.routers.production import RenderIn, _asset_dict, _enqueue, _shot_dict
from src.routers.agent import RunIn, execute_run

router = APIRouter(prefix="/api/v1/open", tags=["开放平台"])


# ---------- schemas ----------
class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    note: str = ""
    scopes: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None


class OpenShotIn(BaseModel):
    drama_id: int
    episode: int = 1
    title: str = ""
    prompt: str = ""
    dialogue: str = ""
    voice_id: str | None = None
    duration_sec: float = Field(default=5.0, ge=1.0, le=60.0)
    aspect: str = "9:16"
    character_ids: list[int] = Field(default_factory=list)
    scene_id: int | None = None
    provider: str = "auto"
    model_id: str | None = None
    quality: str = "draft"


def _key_dict(k: ApiKey) -> dict:
    return {
        "id": k.id, "tenant_id": k.tenant_id, "user_id": k.user_id,
        "name": k.name, "note": k.note, "prefix": k.prefix,
        "scopes": k.scopes or [], "status": k.status,
        "last_used_at": str(k.last_used_at) if k.last_used_at else None,
        "expires_at": str(k.expires_at) if k.expires_at else None,
        "created_at": str(k.created_at),
    }


# ================= Key 管理（登录 JWT） =================
@router.post("/keys")
async def create_key(payload: KeyIn, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    token = "drk_" + uuid.uuid4().hex
    token_hash = hash_token(token)
    async with AsyncSessionLocal() as sess:
        key = ApiKey(
            tenant_id=tenant_id, user_id=getattr(user, "id", None),
            name=payload.name, note=payload.note,
            prefix=token[:12], token_hash=token_hash,
            scopes=payload.scopes, status=ApiKey.STATUS_ACTIVE,
            expires_at=payload.expires_at,
        )
        sess.add(key)
        await sess.commit()
        await sess.refresh(key)
        # 明文 token 仅此一次返回，库里只留哈希
        return {**_key_dict(key), "token": token}


@router.get("/keys")
async def list_keys(user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(ApiKey).where(ApiKey.tenant_id == tenant_id)
                                 .order_by(desc(ApiKey.id)))
        return {"data": [_key_dict(k) for k in res.scalars().all()]}


@router.delete("/keys/{key_id}")
async def revoke_key(key_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        key = await sess.get(ApiKey, key_id)
        if not key or int(key.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="API Key 不存在")
        key.status = ApiKey.STATUS_REVOKED
        await sess.commit()
        return {"ok": True, "status": ApiKey.STATUS_REVOKED}


# ================= 开放业务端点（API Key） =================
@router.get("/meta/models")
async def open_models(key: ApiKey = Depends(get_api_key)):
    """对外开放可用模型池与当前可用性。"""
    await require_scope(key, "models:read")
    health = await asyncio.to_thread(provider_health)
    return {"data": model_registry.describe_models(health)}


@router.post("/shots")
async def open_submit_shot(payload: OpenShotIn, key: ApiKey = Depends(get_api_key)):
    """提交单镜头生成任务，返回镜头状态与产物占位。"""
    await require_scope(key, "shots:write")
    principal = api_principal(key)
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, payload.drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        # 按剧目+集续编 seq，避免与既有镜头撞 uk_shot_seq 唯一索引
        seq_res = await sess.execute(
            select(func.max(ProdShot.seq)).where(
                ProdShot.drama_id == payload.drama_id, ProdShot.episode == payload.episode))
        seq = int(seq_res.scalar() or 0) + 1
        shot = ProdShot(
            tenant_id=tenant_id, drama_id=payload.drama_id, episode=payload.episode,
            seq=seq, title=payload.title, prompt=payload.prompt, dialogue=payload.dialogue,
            voice_id=payload.voice_id, duration_sec=payload.duration_sec, aspect=payload.aspect,
            character_ids=payload.character_ids, scene_id=payload.scene_id,
            provider=payload.provider, model_id=payload.model_id, quality=payload.quality,
        )
        sess.add(shot)
        await sess.commit()
        await sess.refresh(shot)

    out = await _enqueue(
        shot.id,
        RenderIn(quality=payload.quality, provider=payload.provider, model_id=payload.model_id),
        principal, rerender=False,
    )
    return out


@router.get("/shots/{shot_id}")
async def open_get_shot(shot_id: int, key: ApiKey = Depends(get_api_key)):
    """查询镜头状态、进度与产物 URL。"""
    await require_scope(key, "shots:read")
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        shot = await sess.get(ProdShot, shot_id)
        if not shot or int(shot.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="镜头不存在")
        return _shot_dict(shot)


@router.get("/batches/{batch_id}")
async def open_get_batch(batch_id: int, key: ApiKey = Depends(get_api_key)):
    """查询批量出片批次状态与镜头清单。"""
    await require_scope(key, "batches:read")
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        b = await sess.get(WorkflowBatch, batch_id)
        if not b or int(b.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="批次不存在")
        return {
            "id": b.id, "template_id": b.template_id, "drama_id": b.drama_id,
            "name": b.name, "status": b.status, "shots": b.shots or [],
            "total": b.total, "done": b.done, "failed": b.failed,
            "error": b.error or "", "created_at": str(b.created_at),
            "finished_at": str(b.finished_at) if b.finished_at else None,
        }


def _drama_dict(d: Drama) -> dict:
    return {
        "id": d.id, "title": d.title, "cover": d.cover, "description": d.description,
        "status": d.status, "price": float(d.price or 0), "final_video_url": d.final_video_url,
        "free_preview_sec": d.free_preview_sec, "ai_generated": bool(d.ai_generated),
        "created_at": str(d.created_at),
    }


@router.get("/dramas")
async def open_list_dramas(key: ApiKey = Depends(get_api_key)):
    """开放剧目列表（按 API Key 所属租户）。"""
    await require_scope(key, "dramas:read")
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(
            select(Drama).where(Drama.tenant_id == tenant_id).order_by(desc(Drama.id)))
        return {"data": [_drama_dict(d) for d in res.scalars().all()]}


@router.get("/dramas/{drama_id}")
async def open_get_drama(drama_id: int, key: ApiKey = Depends(get_api_key)):
    """开放剧目详情。"""
    await require_scope(key, "dramas:read")
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        d = await sess.get(Drama, drama_id)
        if not d or int(d.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="剧目不存在")
        return _drama_dict(d)


@router.get("/assets")
async def open_list_assets(kind: str | None = None, drama_id: int | None = None,
                          key: ApiKey = Depends(get_api_key)):
    """开放素材列表（可按类型 / 剧目过滤）。"""
    await require_scope(key, "assets:read")
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        stmt = select(ProdAsset).where(ProdAsset.tenant_id == tenant_id)
        if kind:
            stmt = stmt.where(ProdAsset.kind == kind)
        if drama_id is not None:
            stmt = stmt.where(ProdAsset.drama_id == drama_id)
        res = await sess.execute(stmt.order_by(desc(ProdAsset.id)).limit(500))
        return {"data": [_asset_dict(a) for a in res.scalars().all()]}


@router.get("/shots")
async def open_list_shots(drama_id: int | None = None, episode: int | None = None,
                         key: ApiKey = Depends(get_api_key)):
    """开放镜头列表（可按剧目 / 集数过滤；不传剧目则返回本租户全部镜头）。"""
    await require_scope(key, "shots:read")
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        stmt = select(ProdShot).where(ProdShot.tenant_id == tenant_id)
        if drama_id is not None:
            stmt = stmt.where(ProdShot.drama_id == drama_id)
        if episode is not None:
            stmt = stmt.where(ProdShot.episode == episode)
        res = await sess.execute(stmt.order_by(ProdShot.episode, ProdShot.seq))
        return {"data": [_shot_dict(s) for s in res.scalars().all()]}


@router.get("/batches")
async def open_list_batches(key: ApiKey = Depends(get_api_key)):
    """开放批量出片批次列表。"""
    await require_scope(key, "batches:read")
    tenant_id = int(key.tenant_id)
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(
            select(WorkflowBatch).where(WorkflowBatch.tenant_id == tenant_id)
            .order_by(desc(WorkflowBatch.id)).limit(200))
        rows = []
        for b in res.scalars().all():
            rows.append({
                "id": b.id, "template_id": b.template_id, "drama_id": b.drama_id,
                "name": b.name, "status": b.status, "total": b.total, "done": b.done,
                "failed": b.failed, "error": b.error or "", "created_at": str(b.created_at),
                "finished_at": str(b.finished_at) if b.finished_at else None,
            })
        return {"data": rows}


@router.post("/agents/invoke")
async def open_invoke_agent(payload: RunIn, key: ApiKey = Depends(get_api_key)):
    """开放触发 Agent 编排：剧本/草稿 → 匹配素材 → 落地镜头 → 自动入队。"""
    await require_scope(key, "agents:write")
    principal = api_principal(key)
    return await execute_run(payload, principal)


# ================= 扩展位（MCP / Plugin） =================
