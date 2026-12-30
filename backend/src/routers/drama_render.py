from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, desc
from src.db.database import AsyncSessionLocal
from src.models.drama_render import DramaRenderTask
from src.core.auth import get_current_user
from src.tasks.drama_render_task import render_drama_flow
from src.core.billing import QuotaError, reserve_render_minutes, tenant_of
import uuid
from datetime import datetime

router = APIRouter(prefix="/api/v1/drama-render", tags=["短剧渲染打包"])

# 单次渲染预扣分钟上限：前端/旧测试曾传 999 这类占位脏值，超过即视为无效并回退默认，
# 避免一笔预扣把租户额度一次性压空。
MAX_PREPAY_MINUTES = 120.0
DEFAULT_PREPAY_MINUTES = 1.0


def _safe_minutes(v) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return DEFAULT_PREPAY_MINUTES
    if not (v > 0):
        return DEFAULT_PREPAY_MINUTES
    return min(v, MAX_PREPAY_MINUTES)


class DramaRenderCreate(BaseModel):
    name: str
    flow_graph: dict
    estimate_minutes: float = 1.0

class DramaRenderOut(BaseModel):
    id: int
    task_id: str
    name: str
    status: str
    progress: float
    output_path: str
    error_msg: str
    created_at: datetime
    finished_at: datetime | None
    class Config:
        from_attributes = True

@router.post("/create", response_model=DramaRenderOut)
async def create_render_task(payload: DramaRenderCreate, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    task_id = uuid.uuid4().hex

    # 先把任务落库（pending），再预扣额度：这样即使预扣失败也有记录可查，
    # 不会出现「扣了钱但没有任务」的黑账。
    estimate = _safe_minutes(payload.estimate_minutes)
    async with AsyncSessionLocal() as sess:
        task = DramaRenderTask(
            task_id=task_id,
            tenant_id=str(tenant_id),   # 必须落库：调度器回收/退款都要靠它定位租户
            name=payload.name,
            flow_graph=payload.flow_graph,
            status="pending",
            progress=0.0
        )
        sess.add(task)
        await sess.commit()
        await sess.refresh(task)

    # 预扣：额度不足返回 400 并把这条任务标 failed（不留悬空的 pending 记录）
    try:
        await reserve_render_minutes(tenant_id, task_id, estimate,
                                     f"渲染预扣：{payload.name[:60]}")
    except QuotaError as exc:
        async with AsyncSessionLocal() as sess:
            t = await sess.get(DramaRenderTask, task.id)
            t.status = "failed"
            t.error_msg = str(exc)
            t.finished_at = datetime.utcnow()
            await sess.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    render_drama_flow.delay(task_id, tenant_id, estimate)
    return task

@router.get("/list", response_model=list[DramaRenderOut])
async def list_render_task(user=Depends(get_current_user), limit: int=20):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(
            select(DramaRenderTask).order_by(desc(DramaRenderTask.created_at)).limit(limit)
        )
        return res.scalars().all()

@router.get("/{task_id}", response_model=DramaRenderOut)
async def get_task(task_id: str, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(DramaRenderTask).where(DramaRenderTask.task_id == task_id))
        task = res.scalar_one_or_none()
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        return task
