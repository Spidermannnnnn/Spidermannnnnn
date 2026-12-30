"""审计日志查询（/api/v1/audit/log）。

修了两处：
① 原来 page/size 形同虚设（查全表再返回全部行），现在真分页；
② 原来直接 return ORM 对象，序列化会带 ``_sa_instance_state``，改成显式 dict。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select

from src.core.rbac import require_permission
from src.db.database import AsyncSessionLocal
from src.models.audit_log import AuditLog

router = APIRouter(prefix="/audit", tags=["审计日志"])


@router.get("/log")
async def get_audit_log(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=200),
    user_id: int | None = None,
    action: str | None = None,
    _=Depends(require_permission("audit:read")),
):
    async with AsyncSessionLocal() as session:
        stmt = select(AuditLog)
        if user_id is not None:
            stmt = stmt.where(AuditLog.user_id == user_id)
        if action:
            stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
        total = int(
            (await session.execute(select(func.count(AuditLog.id)).select_from(stmt.subquery()))).scalar_one()
        )
        rows = (
            await session.execute(
                stmt.order_by(desc(AuditLog.created_at), desc(AuditLog.id))
                .offset((page - 1) * size).limit(size)
            )
        ).scalars().all()
    items = [
        {
            "id": r.id,
            "user_id": r.user_id,
            "action": r.action,
            "created_at": r.created_at.isoformat() if hasattr(r.created_at, "isoformat") else (
                str(r.created_at) if r.created_at else None),
        }
        for r in rows
    ]
    return {"total": total, "items": items, "page": page, "size": size}
