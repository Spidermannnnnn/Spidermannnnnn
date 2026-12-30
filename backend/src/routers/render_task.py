from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.render_task import RenderTask
from sqlalchemy import select, func
import json
from datetime import datetime

router = APIRouter(prefix="/render_task", tags=["渲染任务管理｜日志｜下载"])

class RenderUpdateReq(BaseModel):
    status: str
    log: str | None = None
    video_url: str | None = None

# 任务列表分页
@router.get("/list")
async def task_list(page:int=1, size:int=10, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(RenderTask).where(RenderTask.user_id == user.id).order_by(RenderTask.id.desc()).offset((page-1)*size).limit(size)
        total_stmt = select(func.count(RenderTask.id)).where(RenderTask.user_id == user.id)
        res = await session.execute(stmt)
        total_res = await session.execute(total_stmt)
        items = res.scalars().all()
        total = total_res.scalar()
        return {"total": total, "items": items}

# 任务详情（日志）
@router.get("/{task_id}")
async def task_detail(task_id:int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(RenderTask).where(RenderTask.id == task_id, RenderTask.user_id == user.id)
        obj = await session.scalar(stmt)
        if not obj:
            raise HTTPException(404, "任务不存在")
        return obj

# 内部接口：worker更新状态、日志、成片地址（给dramatiq worker调用）
@router.put("/{task_id}/update")
async def task_update(task_id:int, req:RenderUpdateReq, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(RenderTask).where(RenderTask.id == task_id, RenderTask.user_id == user.id)
        obj = await session.scalar(stmt)
        if not obj:
            raise HTTPException(404, "任务不存在")
        obj.status = req.status
        if req.log:
            obj.log = req.log
        if req.video_url:
            obj.video_url = req.video_url
        await session.commit()
        return {"msg":"更新成功"}

# 取消任务
@router.post("/{task_id}/cancel")
async def task_cancel(task_id:int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(RenderTask).where(RenderTask.id == task_id, RenderTask.user_id == user.id)
        obj = await session.scalar(stmt)
        if not obj:
            raise HTTPException(404, "任务不存在")
        if obj.status in ["done", "failed"]:
            raise HTTPException(400, "任务已结束，无法取消")
        obj.status = "canceled"
        obj.log = (obj.log or "") + f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 用户取消任务"
        await session.commit()
        return {"msg":"任务已取消"}

# 删除任务
@router.delete("/{task_id}")
async def task_delete(task_id:int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(RenderTask).where(RenderTask.id == task_id, RenderTask.user_id == user.id)
        obj = await session.scalar(stmt)
        if not obj:
            raise HTTPException(404, "任务不存在")
        await session.delete(obj)
        await session.commit()
        return {"msg":"删除成功"}
