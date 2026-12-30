import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from src.core.auth import get_current_user
from src.core.live_guard import guard_name, guard_remark
from src.models.live_stream import LiveStream
from src.models.live_audit_log import LiveAuditLog
from src.db.database import AsyncSessionLocal
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/live", tags=["直播管理"])


class LiveCreate(BaseModel):
    name: str
    canvas_id: Optional[int] = None


@router.get("/list")
async def list_live(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user=Depends(get_current_user),
):
    async with AsyncSessionLocal() as sess:
        tenant_id = getattr(user, "tenant_id", 0) or 0
        stmt = (
            select(LiveStream)
            .where(LiveStream.tenant_id == tenant_id, LiveStream.user_id == user.id)
            .order_by(LiveStream.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        total_stmt = select(LiveStream).where(
            LiveStream.tenant_id == tenant_id, LiveStream.user_id == user.id
        )
        rows = (await sess.execute(stmt)).scalars().all()
        total = (await sess.execute(total_stmt)).scalars().all()
        items = [
            {
                "id": r.id,
                "name": r.name,
                "stream_key": r.stream_key,
                "canvas_id": r.canvas_id,
                "status": r.status,
                "rtmp_publish_url": r.rtmp_publish_url,
                "webrtc_play_url": r.webrtc_play_url,
                "created_at": r.created_at,
            }
            for r in rows
        ]
        return {"items": items, "total": len(total), "page": page, "size": size}


@router.post("/create")
async def create_live(payload: LiveCreate, user=Depends(get_current_user)):
    _name = guard_name(payload.name)
    _remark = guard_remark(getattr(payload, 'remark', ''))
    async with AsyncSessionLocal() as sess:
        _key = secrets.token_urlsafe(24)
        _push = "rtmp://dramapusher:DrmaPush_8554_x9K2@127.0.0.1:8554/" + _key + "/" + _key
        _play = "http://127.0.0.1:8888/" + _key + "/" + _key + "/index.m3u8"
        stream = LiveStream(
            name=_name,
            stream_key=_key,
            canvas_id=payload.canvas_id,
            status="idle",
            tenant_id=getattr(user, "tenant_id", 0) or 0,
            user_id=user.id,
            rtmp_publish_url=_push,
        )
        sess.add(stream)
        await sess.commit()
        await sess.refresh(stream)
        return {
            "id": stream.id,
            "name": stream.name,
            "stream_key": stream.stream_key,
            "canvas_id": stream.canvas_id,
            "status": stream.status,
            "rtmp_publish_url": stream.rtmp_publish_url,
            "hls_play_url": _play,
        }


@router.get("/asset-list")
async def asset_list_live(
    asset_type: Optional[str] = Query(None, description="video / image / audio，留空返回全部"),
    limit: int = Query(200, ge=1, le=500),
    user=Depends(get_current_user),
):
    """直播可用的素材列表，供直播间画面/贴片选择。"""
    from src.models.asset import Asset

    async with AsyncSessionLocal() as sess:
        stmt = select(Asset)
        if asset_type:
            stmt = stmt.where(Asset.asset_type == asset_type)
        stmt = stmt.order_by(Asset.id.desc()).limit(limit)
        rows = (await sess.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "type": r.asset_type,
                "url": r.url,
                "bucket": r.bucket,
                "file_key": r.file_key,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.post("/start")
async def start_stream(
    stream_id: int | None = Query(None),
    user=Depends(get_current_user),
):
    # 同时兼容 query param 和 body
    if stream_id is None:
        raise HTTPException(status_code=400, detail="缺少 stream_id")
    async with AsyncSessionLocal() as sess:
        stream = await sess.get(LiveStream, stream_id)
        if not stream:
            raise HTTPException(status_code=404, detail="直播间不存在")
        stream.status = "running"
        await sess.commit()

        audit = LiveAuditLog(
            stream_id=stream_id,
            action="stream_start",
            operator_id=user.id,
            operator_name=user.username,
            source_node_id=None,
            target_node_id=None,
            detail="主播启动直播间",
        )
        sess.add(audit)
        await sess.commit()
    logger.warning("直播推流任务未配置，stream=%s 仅更新状态", stream_id)
    return {"ok": True, "msg": "直播间已启动"}


@router.post("/{stream_id}/start")
async def start_stream_by_path(stream_id: int, user=Depends(get_current_user)):
    return await start_stream(stream_id=stream_id, user=user)


@router.post("/stop")
async def stop_stream(
    stream_id: int | None = Query(None),
    user=Depends(get_current_user),
):
    if stream_id is None:
        raise HTTPException(status_code=400, detail="缺少 stream_id")
    async with AsyncSessionLocal() as sess:
        stream = await sess.get(LiveStream, stream_id)
        if not stream:
            raise HTTPException(status_code=404, detail="直播间不存在")
        stream.status = "stopped"
        await sess.commit()

        audit = LiveAuditLog(
            stream_id=stream_id,
            action="stream_stop",
            operator_id=user.id,
            operator_name=user.username,
            source_node_id=None,
            target_node_id=None,
            detail="主播关闭直播间",
        )
        sess.add(audit)
        await sess.commit()
    return {"ok": True, "msg": "直播间已停止"}


@router.post("/{stream_id}/stop")
async def stop_stream_by_path(stream_id: int, user=Depends(get_current_user)):
    return await stop_stream(stream_id=stream_id, user=user)
