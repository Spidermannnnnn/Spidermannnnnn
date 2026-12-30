"""渲染任务查询/取消/删除（老画布页用的 /api/v1/render/*）。

原实现引用 ``RenderTask.tenant_id``，而 render_task 表**没有这一列**（真实列：
id/title/canvas_id/user_id/status/log/flow_data/video_url/...），所以每个请求都会
AttributeError 500。另外它把 ``user_id``/``tenant_id`` 当**客户端入参**直接用于过滤，
等于任何人都能传别人的 user_id 看别人的任务（IDOR）。

这里改成：身份只从 token 取（``user.id``），tenant_id 入参保留但不再参与过滤（老前端兼容）。
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.render_task import RenderTask

router = APIRouter(tags=["渲染任务（老画布页兼容）"])


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def _iso(v) -> str | None:
    if v is None:
        return None
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def _row(t: RenderTask) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "canvas_id": t.canvas_id,
        "status": t.status,
        "video_url": t.video_url,
        "srt_url": t.srt_url,
        "log": t.log,
        "created_at": _iso(t.created_at),
    }


@router.get("")
async def list_render_task(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    status: Optional[str] = None,
    tenant_id: Optional[int] = None,   # 老前端还在传，忽略（表里没这列）
    user_id: Optional[int] = None,     # 同上，忽略：只按 token 身份过滤
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    base = select(RenderTask).where(RenderTask.user_id == user.id)
    if status:
        base = base.where(RenderTask.status == status)
    rows = (
        await db.execute(base.order_by(desc(RenderTask.created_at)).offset((page - 1) * size).limit(size))
    ).scalars().all()
    total = (
        await db.execute(
            select(func.count(RenderTask.id)).where(
                RenderTask.user_id == user.id, *([RenderTask.status == status] if status else [])
            )
        )
    ).scalar_one()
    return {"list": [_row(t) for t in rows], "total": int(total), "page": page, "size": size}


async def _own(db: AsyncSession, task_id: int, user) -> RenderTask:
    t = (
        await db.execute(select(RenderTask).where(RenderTask.id == task_id, RenderTask.user_id == user.id))
    ).scalars().first()
    if not t:
        raise HTTPException(404, "任务不存在")
    return t


@router.get("/{task_id}")
async def get_render_detail(
    task_id: int,
    tenant_id: Optional[int] = None,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    t = await _own(db, task_id, user)
    out = _row(t)
    out["flow_data"] = t.flow_data
    return out


@router.put("/{task_id}/cancel")
async def cancel_render_task(
    task_id: int,
    tenant_id: Optional[int] = None,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    t = await _own(db, task_id, user)
    if t.status not in ("pending", "running"):
        raise HTTPException(400, "只能取消等待/运行中任务")
    t.status = "cancelled"
    await db.commit()
    return {"msg": "任务已取消"}


@router.delete("/{task_id}")
async def delete_render_task(
    task_id: int,
    tenant_id: Optional[int] = None,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    t = await _own(db, task_id, user)
    await db.delete(t)
    await db.commit()
    return {"msg": "删除成功"}
