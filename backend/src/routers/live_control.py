import json
import redis.asyncio as aioredis
from fastapi import HTTPException, APIRouter, Depends, Query
from sqlalchemy import select, desc
from src.config import settings
from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.live_stream import LiveStream
from src.models.live_audit_log import LiveAuditLog

router = APIRouter(prefix="/live/control", tags=["直播控制｜手动切镜头｜审计"])
redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)


@router.post("/switch-node")
async def manual_switch_node(
    stream_id: int,
    target_node_id: str,
    source_node_id: str | None = None,
    user=Depends(get_current_user),
):
    """先捞库比归属，再写审计，最后才许下发切换指令到 worker。"""
    _tn = str(target_node_id or "")
    if len(_tn) > 128 or any(ch in _tn for ch in "..\\/'\";$` \n\r"):
        raise HTTPException(400, "bad target_node_id")
    async with AsyncSessionLocal() as session:
        _row = await session.get(LiveStream, stream_id)
        if _row is None:
            raise HTTPException(404, "room not found")
        if int(getattr(_row, "user_id", 0) or 0) != int(user.id) and not bool(getattr(user, "is_superuser", False)):
            raise HTTPException(403, "cannot switch another principal's stream")
        audit = LiveAuditLog(
            stream_id=stream_id,
            action="manual_switch",
            operator_id=user.id,
            operator_name=getattr(user, "username", str(user.id)),
            source_node_id=source_node_id,
            target_node_id=_tn,
            detail="主播后台手动强制切换镜头",
        )
        session.add(audit)
        await session.commit()


@router.get("/audit/list")
async def list_audit(
    stream_id: int = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(get_current_user),
):
    """直播间操作审计日志：谁、何时、做了什么镜头操作。"""
    async with AsyncSessionLocal() as session:
        stmt = select(LiveAuditLog).where(LiveAuditLog.stream_id == stream_id) \
            .order_by(desc(LiveAuditLog.created_at)) \
            .offset((page - 1) * page_size).limit(page_size)
        res = await session.execute(stmt)
        items = res.scalars().all()
        total_stmt = select(LiveAuditLog.id).where(LiveAuditLog.stream_id == stream_id)
        total = len((await session.execute(total_stmt)).scalars().all())
        return {"total": total, "page": page, "page_size": page_size, "list": items}
