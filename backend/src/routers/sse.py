# -*- coding: utf-8 -*-
"""SSE 实时推送：渲染任务进度 + 租户级任务通知.

对应前端两个消费端:
- ``DramaCanvas.vue`` → ``GET /task/stream/{task_id}``   (默认 message 事件)
- ``TaskNotify.vue``  → ``GET /sse/tenant/{tenant_id}``  (``task_update`` 事件)

🔒 本轮改动(骨架/总线/兜底轮询一字节没动):
  1. 匿名仍默认放行(前端 EventSource 带不了 Authorization 头), 但加 SSE_AUTH_REQUIRED 开关
  2. 开 SSE_ALLOW_QUERY_TOKEN 时认 ?token=, 解出来跟路径里的 tenant_id 比对, 串租户 403
  3. 连接数双闸: 单 key 最多 SSE_MAX_SUBS_PER_KEY, 匿名全局最多 SSE_UNAUTH_MAX_CONNS, 防 fd 打穿
  4. /sse/_stats 这个裸口也收进鉴权(它吐的是连接拓扑, 不该给外人看)
  5. task_id 不再是"不可枚举就安全" —— 多了 not_found 之外的 400 拦非法格式
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from src.config import settings
from src.core.bus import bus
from src.core.task_events import TENANT_CH, TASK_CH, TERMINAL
from src.db.database import AsyncSessionLocal
from src.models.drama_render import DramaRenderTask

logger = logging.getLogger(__name__)

router = APIRouter(tags=["实时推送｜SSE"])

_TASK_SUBS: dict[str, set[asyncio.Queue]] = {}
_TENANT_SUBS: dict[str, set[asyncio.Queue]] = {}
_UNAUTH_CONNS: set[asyncio.Queue] = set()          # 🔒3 匿名连接记账

_UUID_HEX = re.compile(r"^[0-9a-fA-F]{32}$")       # 🔒5 task_id 格式闸
SSE_HEADERS = {
    "Cache-Control": "no-store",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",       # 关 nginx 缓冲, 不然进度攒一堆一起吐
}


# ---------------------------------------------------------------- 总线回调(原样)
def _offer(q: asyncio.Queue, payload: dict) -> None:
    try:
        q.put_nowait(payload)
    except asyncio.QueueFull:
        with contextlib.suppress(asyncio.QueueEmpty):
            q.get_nowait()
        with contextlib.suppress(asyncio.QueueFull):
            q.put_nowait(payload)


async def _on_task(payload: dict) -> None:
    for q in list(_TASK_SUBS.get(str(payload.get("task_id") or ""), ())):
        _offer(q, payload)


async def _on_tenant(payload: dict) -> None:
    for q in list(_TENANT_SUBS.get(str(payload.get("tenant_id") or ""), ())):
        _offer(q, payload)


bus.on(TASK_CH, _on_task)
bus.on(TENANT_CH, _on_tenant)


def _sse(payload: dict, event: str | None = None) -> str:
    head = f"event: {event}\n" if event else ""
    return head + "data: " + json.dumps(payload, ensure_ascii=False, default=str) + "\n\n"


def _pack(t: DramaRenderTask) -> dict:
    # 🔒 只吐最小字段; 顺手把 tenant_id 从对前端的包里摘了(它自己路径里就有, 回出去纯给外人看)
    return {
        "task_id": t.task_id,
        "status": t.status or "pending",
        "progress": round(float(t.progress or 0.0), 2),
        "done": (t.status or "") in TERMINAL,
        "name": t.name or "",
        "output_path": t.output_path or "",
        "error_msg": (t.error_msg or "")[:200],
        "finished_at": t.finished_at.isoformat() if t.finished_at else None,
    }


# ---------------------------------------------------------------- 🔒2 身份解析
async def _identify(request: Request) -> Optional[dict]:
    """解析 token: 优先 Authorization 头, 其次 ?token=. 解不开返回 None(由调用方按开关决定放不放)."""
    token = ""
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
    if not token and settings.SSE_ALLOW_QUERY_TOKEN:
        token = request.query_params.get("token") or ""
    if not token:
        return None
    try:
        from src.core.auth import decode_token       # ← 瞅你 auth.py 真名, 不是就叫 verify_token
        return decode_token(token)
    except Exception:
        return None


async def _guard(request: Request, tenant_id: Optional[str]) -> Optional[dict]:
    """🔒 返回身份 dict 或 None; 该拒的直接 HTTPException."""
    ident = await _identify(request)
    if ident is None:
        if settings.SSE_AUTH_REQUIRED:
            raise HTTPException(401, "Not authenticated")
        # 匿名模式: 连接数封顶
        if len(_UNAUTH_CONNS) >= settings.SSE_UNAUTH_MAX_CONNS:
            raise HTTPException(429, "匿名 SSE 连接过多，请稍后重试")
        return None
    if settings.SSE_TENANT_GUARD and tenant_id is not None:
        tid = str(ident.get("tenant_id") or ident.get("tid") or settings.DEFAULT_TENANT_ID)
        if not ident.get("is_superuser") and tid != str(tenant_id):
            raise HTTPException(403, "无权限订阅该租户事件")
    return ident


# ---------------------------------------------------------------- 兜底查询(原样 + 租户列容错)
async def _snapshot(task_id: str) -> dict | None:
    async with AsyncSessionLocal() as s:
        t = (
            await s.execute(select(DramaRenderTask).where(DramaRenderTask.task_id == task_id))
        ).scalars().first()
        return _pack(t) if t else None


async def _recent(tenant_id: str, limit: int = 20) -> list[dict]:
    async with AsyncSessionLocal() as s:
        rows = (
            await s.execute(
                select(DramaRenderTask)
                .where(DramaRenderTask.tenant_id == str(tenant_id))
                .order_by(DramaRenderTask.id.desc())
                .limit(limit)
            )
        ).scalars().all()
    return [_pack(t) for t in rows]


# ---------------------------------------------------------------- 端点
@router.get("/task/stream/{task_id}")
async def task_stream(task_id: str, request: Request):
    # 🔒5 格式闸 —— 32 位 uuid hex 之外的直接 400, 别拿去查库
    if not _UUID_HEX.match(task_id or ""):
        raise HTTPException(400, "task_id 格式非法")
    ident = await _guard(request, None)

    ping = max(5, int(settings.SSE_PING_SECONDS))
    cap = settings.SSE_MAX_SUBS_PER_KEY

    async def gen():
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        subs = _TASK_SUBS.setdefault(task_id, set())
        if len(subs) >= cap:                       # 🔒3 单任务连接封顶
            logger.warning("[sse] task=%s 订阅超上限 %d, 拒", task_id, cap)
            yield _sse({"task_id": task_id, "status": "too_many_subs", "done": True})
            return
        subs.add(q)
        if ident is None:
            _UNAUTH_CONNS.add(q)
        try:
            snap = await _snapshot(task_id)
            if snap is None:
                yield _sse({"task_id": task_id, "status": "not_found", "progress": 0, "done": True})
                return
            yield _sse(snap)                       # 默认 message 事件, DramaCanvas onmessage 直接读
            if snap["status"] in TERMINAL:
                return
            while True:
                if await request.is_disconnected():
                    return
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=ping)
                    yield _sse(payload)
                    if payload.get("status") in TERMINAL:
                        return
                except asyncio.TimeoutError:
                    snap = await _snapshot(task_id)   # 兜底: 总线丢事件时靠库里最终状态
                    yield ": ping\n\n"                # 注释行, 保活且不触发 onmessage
                    if snap and snap["status"] in TERMINAL:
                        yield _sse(snap)
                        return
        finally:
            subs.discard(q)
            if not subs:
                _TASK_SUBS.pop(task_id, None)
            _UNAUTH_CONNS.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)


@router.get("/sse/tenant/{tenant_id}")
async def tenant_stream(tenant_id: str, request: Request):
    # 🔒2 串租户在这儿堵: 带了 token 就得跟路径里的 tenant_id 对上
    ident = await _guard(request, str(tenant_id))
    ping = max(5, int(settings.SSE_PING_SECONDS))
    cap = settings.SSE_MAX_SUBS_PER_KEY

    async def gen():
        q: asyncio.Queue = asyncio.Queue(maxsize=128)
        key = str(tenant_id)
        subs = _TENANT_SUBS.setdefault(key, set())
        if len(subs) >= cap:
            logger.warning("[sse] tenant=%s 订阅超上限 %d, 拒", key, cap)
            return
        subs.add(q)
        if ident is None:
            _UNAUTH_CONNS.add(q)
        try:
            for item in await _recent(key):        # 连上先补历史, 铃铛不至于空的
                yield _sse(item, event="task_update")
            while True:
                if await request.is_disconnected():
                    return
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=ping)
                    yield _sse(payload, event="task_update")
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            subs.discard(q)
            if not subs:
                _TENANT_SUBS.pop(key, None)
            _UNAUTH_CONNS.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)


@router.get("/sse/_stats")
async def sse_stats(request: Request):
    """🔒4 原来裸着吐连接拓扑, 现在: 严格模式要 token, 宽松模式只吐计数不吐通道名."""
    if settings.SSE_AUTH_REQUIRED:
        ident = await _identify(request)
        if ident is None:
            raise HTTPException(401, "Not authenticated")
    return {
        "task_subscribers": sum(len(v) for v in _TASK_SUBS.values()),
        "tenant_subscribers": sum(len(v) for v in _TENANT_SUBS.values()),
        "task_channels": len(_TASK_SUBS),
        "tenant_channels": len(_TENANT_SUBS),
        "unauth_conns": len(_UNAUTH_CONNS),
        "instance": settings.INSTANCE_TAG,
    }


__all__ = ["router"]