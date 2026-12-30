# -*- coding: utf-8 -*-
"""整集生成任务（gen_job）HTTP 适配层。

队列内核在 ``src/core/queue.py``（幂等入队 / 行锁认领 / 状态流转 / 重试）。
本文件只做 HTTP 接入：

  POST /api/v1/drama/generate            入队一个整集生成任务（Header ``X-Idem-Key`` 幂等）
  GET  /api/v1/drama/generate/state      按 ``job_id`` 查状态与进度
  GET  /api/v1/drama/jobs                最近生成任务列表

⚠️ 路径顺序：本路由必须在 ``drama.py`` 的 ``/drama/{drama_id}`` 之前 include，
   否则静态段 ``generate`` / ``jobs`` 会被 int 参数路由截胡，表现为
   POST 405 Method Not Allowed、GET 422 int_parsing（input="jobs"）。
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.auth import get_current_user
from src.core import queue
from src.db.database import AsyncSessionLocal

router = APIRouter(prefix="/api/v1", tags=["整集生成"])


class GenShot(BaseModel):
    role: str | None = None
    text: str
    dur: float | None = None


class GenReq(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    episode: int = Field(1, ge=1, le=9999)
    shots: list[GenShot] = Field(..., min_length=1)


async def _db():
    async with AsyncSessionLocal() as session:
        yield session


@router.post("/drama/generate")
async def generate(
    payload: GenReq,
    request: Request,
    db: AsyncSession = Depends(_db),
    user=Depends(get_current_user),
):
    """入队整集生成任务。

    幂等：同一 ``X-Idem-Key``（或同一剧本 hash）在未失败时复用同一个 job，
    连点不会重复排活；失败的任务会被重新置 queued 重试。
    """
    shots = [s.model_dump() for s in payload.shots]
    script_hash = queue.hash_script(payload.title, shots, payload.episode)
    idem_key = request.headers.get("X-Idem-Key") or None

    job = await queue.enqueue(
        db,
        episode_id=payload.episode,
        script_hash=script_hash,
        payload={"title": payload.title, "episode": payload.episode, "shots": shots},
        idem_key=idem_key,
    )
    return await queue.job_public(job)


@router.get("/drama/generate/state")
async def generate_state(
    job_id: str = Query(...),
    db: AsyncSession = Depends(_db),
    user=Depends(get_current_user),
):
    """查询单个生成任务的阶段、进度、日志与结果。"""
    job = await queue.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return await queue.job_public(job)


@router.get("/drama/jobs")
async def list_jobs(
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(_db),
    user=Depends(get_current_user),
):
    """最近生成任务列表（按创建时间倒序）。

    ⚠️ GenJob 模型当前未带 user_id / tenant_id 归属列，暂不做身份过滤；
    多租户隔离补齐归属列后再按当前用户/租户收敛。
    """
    res = await db.execute(
        select(queue.GenJob).order_by(queue.GenJob.created_at.desc()).limit(limit)
    )
    jobs = res.scalars().all()
    return [await queue.job_public(j) for j in jobs]
