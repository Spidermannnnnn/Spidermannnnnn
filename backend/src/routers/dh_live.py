"""AI 数字人直播：把 avatar + canvas + stream 串成可演示的最小闭环。

核心链路：
  1. POST /dh/start  选数字人 + 画布 → 创建会话 → 启动后台 worker
  2. 弹幕 / 手动触发 → 推 Redis 指令 → worker 消费 → 生成镜头视频 → 更新会话
  3. GET  /dh/status 查询当前节点、已播镜头、最近视频
  4. POST /dh/stop   停止会话

mock 模式下用 ffmpeg 合成样片（无需 GPU/权重），验证完整链路。
"""
import asyncio
import json
import logging
from typing import Optional

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, desc

from src.config import settings
from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.avatar import Avatar
from src.models.canvas import Canvas
from src.models.digital_human_session import DigitalHumanSession
from src.models.live_audit_log import LiveAuditLog
from src.models.live_stream import LiveStream

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/dh", tags=["AI 数字人直播"])
redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

# 正在运行的 worker 任务：stream_id -> asyncio.Task
_workers: dict[int, asyncio.Task] = {}


class DhStartPayload(BaseModel):
    stream_id: int
    avatar_id: int
    canvas_id: int


class DhTriggerPayload(BaseModel):
    stream_id: int
    target_node_id: str
    source_node_id: Optional[str] = None


def _audit(stream_id: int, action: str, user, detail: str, target: str | None = None):
    return LiveAuditLog(
        stream_id=stream_id,
        action=action,
        operator_id=user.id if user else None,
        operator_name=getattr(user, "username", None) if user else "system",
        target_node_id=target,
        detail=detail,
    )


# ---------- 后台 worker：消费 Redis 指令，生成镜头视频 ----------

async def _generate_shot_video(canvas: Canvas, node_id: str, session_id: int) -> str | None:
    """用 mock provider 为该节点合成一个 5 秒样片，返回本地文件路径。

    真正的数字人链路应该在这里调 MuseTalk / HeyGen / 本地 GPU；
    这里用 ffmpeg 合成，保证无 GPU 也能端到端跑通。
    """
    from src.core.video_provider import MockProvider

    flow = json.loads(canvas.flow_data or "{}")
    nodes = {n.get("id"): n for n in flow.get("nodes", [])}
    node = nodes.get(node_id)
    if not node:
        logger.warning("dh_live: 节点 %s 不在画布中", node_id)
        return None

    label = (node.get("data") or {}).get("label", node_id)
    prompt = f"数字人直播镜头：{label}"

    try:
        provider = MockProvider()
        result = provider.generate(
            prompt=prompt,
            duration=5.0,
            aspect="9:16",
            quality="draft",
            refs=[],
            shot_id=session_id,
            dialogue=label,
        )
        if result and result.path:
            return result.path
    except Exception as exc:  # noqa: BLE001
        logger.warning("dh_live: mock 生成失败 session=%s node=%s: %s", session_id, node_id, exc)
    return None


async def _worker_loop(stream_id: int, session_id: int) -> None:
    """订阅 Redis live:cmd:{stream_id}，逐条消费切换指令。"""
    key = f"live:cmd:{stream_id}"
    logger.info("dh_live worker 启动 stream=%s session=%s", stream_id, session_id)
    try:
        while True:
            # BRPOP 阻塞 5 秒，让任务能被 cancel
            item = await redis.brpop(key, timeout=5)
            if not item:
                # 检查会话是否还在 running
                async with AsyncSessionLocal() as s:
                    sess = await s.get(DigitalHumanSession, session_id)
                    if not sess or sess.status != "running":
                        break
                continue

            _, raw = item
            try:
                cmd = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue

            target = cmd.get("target_node_id")
            if not target:
                continue

            async with AsyncSessionLocal() as s:
                sess = await s.get(DigitalHumanSession, session_id)
                if not sess:
                    break
                canvas = await s.get(Canvas, sess.canvas_id)
                if not canvas:
                    sess.detail = f"画布 {sess.canvas_id} 不存在"
                    await s.commit()
                    continue

                # 生成镜头视频
                url = await _generate_shot_video(canvas, target, session_id)
                sess.current_node_id = target
                sess.played_shots = (sess.played_shots or 0) + 1
                sess.last_video_url = url
                sess.detail = f"已切换到节点 {target}"
                await s.commit()

                # 写审计
                s.add(LiveAuditLog(
                    stream_id=stream_id,
                    action="dh_auto_switch",
                    operator_id=None,
                    operator_name="dh-worker",
                    target_node_id=target,
                    detail=f"数字人自动切换镜头到 {target}，视频={url}",
                ))
                await s.commit()
                logger.info("dh_live: stream=%s 切换到 %s，第 %s 镜头", stream_id, target, sess.played_shots)
    except asyncio.CancelledError:
        logger.info("dh_live worker 被取消 stream=%s", stream_id)
        raise
    except Exception as exc:  # noqa: BLE001
        # redis-py 在连接被 cancel 时会把 CancelledError 包装成 TimeoutError
        # 这里区分：如果是 stop 主动取消，正常退出；否则记异常
        import redis.exceptions as redis_exc
        if isinstance(exc, (redis_exc.TimeoutError, redis_exc.ConnectionError, TimeoutError)):
            logger.info("dh_live worker Redis 连接断开（stop 或超时）stream=%s", stream_id)
        else:
            logger.exception("dh_live worker 异常 stream=%s: %s", stream_id, exc)
    finally:
        _workers.pop(stream_id, None)


# ---------- REST 端点 ----------

@router.post("/start")
async def dh_start(payload: DhStartPayload, user=Depends(get_current_user)):
    """启动数字人直播会话：选数字人 + 画布，创建会话并启动后台 worker。"""
    async with AsyncSessionLocal() as sess:
        stream = await sess.get(LiveStream, payload.stream_id)
        avatar = await sess.get(Avatar, payload.avatar_id)
        canvas = await sess.get(Canvas, payload.canvas_id)
        if not stream:
            raise HTTPException(status_code=404, detail="直播间不存在")
        if not avatar:
            raise HTTPException(status_code=404, detail="数字人不存在")
        if not canvas:
            raise HTTPException(status_code=404, detail="画布不存在")

        # 同一 stream 已有 running 会话则复用
        existing = await sess.scalar(
            select(DigitalHumanSession)
            .where(DigitalHumanSession.stream_id == payload.stream_id,
                   DigitalHumanSession.status == "running")
            .order_by(desc(DigitalHumanSession.id))
        )
        if existing:
            return {"ok": True, "session_id": existing.id, "msg": "会话已在运行", "reused": True}

        session = DigitalHumanSession(
            stream_id=payload.stream_id,
            avatar_id=payload.avatar_id,
            canvas_id=payload.canvas_id,
            status="running",
            played_shots=0,
            user_id=user.id,
            tenant_id=getattr(user, "tenant_id", 0) or 0,
        )
        sess.add(session)
        stream.status = "running"
        stream.avatar_id = payload.avatar_id
        stream.canvas_id = payload.canvas_id
        sess.add(_audit(payload.stream_id, "dh_start", user,
                        f"启动数字人直播：avatar={avatar.name} canvas={canvas.title}"))
        await sess.commit()
        await sess.refresh(session)
        session_id = session.id

    # 启动后台 worker
    if payload.stream_id not in _workers:
        task = asyncio.create_task(_worker_loop(payload.stream_id, session_id))
        _workers[payload.stream_id] = task

    return {"ok": True, "session_id": session_id, "msg": f"数字人 {avatar.name} 已开播", "reused": False}


@router.post("/stop")
async def dh_stop(stream_id: int = Query(...), user=Depends(get_current_user)):
    """停止数字人直播会话。"""
    async with AsyncSessionLocal() as sess:
        session = await sess.scalar(
            select(DigitalHumanSession)
            .where(DigitalHumanSession.stream_id == stream_id,
                   DigitalHumanSession.status == "running")
            .order_by(desc(DigitalHumanSession.id))
        )
        if not session:
            raise HTTPException(status_code=404, detail="没有正在运行的数字人会话")
        session.status = "stopped"
        stream = await sess.get(LiveStream, stream_id)
        if stream:
            stream.status = "stopped"
        sess.add(_audit(stream_id, "dh_stop", user, "停止数字人直播"))
        await sess.commit()

    task = _workers.pop(stream_id, None)
    if task and not task.done():
        task.cancel()
    return {"ok": True, "msg": "数字人直播已停止"}


@router.get("/status")
async def dh_status(stream_id: int = Query(...), user=Depends(get_current_user)):
    """查询数字人直播会话状态：当前节点、已播镜头、最近视频 URL。"""
    async with AsyncSessionLocal() as sess:
        session = await sess.scalar(
            select(DigitalHumanSession)
            .where(DigitalHumanSession.stream_id == stream_id)
            .order_by(desc(DigitalHumanSession.id))
        )
        if not session:
            return {"ok": False, "msg": "该直播间还没有数字人会话", "session": None}
        avatar = await sess.get(Avatar, session.avatar_id)
        return {
            "ok": True,
            "session": {
                "id": session.id,
                "stream_id": session.stream_id,
                "avatar_id": session.avatar_id,
                "avatar_name": avatar.name if avatar else None,
                "canvas_id": session.canvas_id,
                "current_node_id": session.current_node_id,
                "played_shots": session.played_shots,
                "status": session.status,
                "last_video_url": session.last_video_url,
                "detail": session.detail,
                "created_at": str(session.created_at),
            },
            "worker_alive": stream_id in _workers and not _workers[stream_id].done(),
        }


@router.post("/trigger")
async def dh_trigger(payload: DhTriggerPayload, user=Depends(get_current_user)):
    """模拟弹幕触发分支切换（演示/测试用）：直接推指令到 Redis 队列。"""
    async with AsyncSessionLocal() as sess:
        session = await sess.scalar(
            select(DigitalHumanSession)
            .where(DigitalHumanSession.stream_id == payload.stream_id,
                   DigitalHumanSession.status == "running")
        )
        if not session:
            raise HTTPException(status_code=404, detail="数字人会话未运行")
        sess.add(_audit(payload.stream_id, "dh_trigger", user,
                        f"触发分支切换到 {payload.target_node_id}",
                        target=payload.target_node_id))
        await sess.commit()

    cmd = {
        "cmd": "dh_trigger",
        "stream_id": payload.stream_id,
        "target_node_id": payload.target_node_id,
        "source_node_id": payload.source_node_id,
        "operator_id": user.id,
        "operator_name": getattr(user, "username", str(user.id)),
    }
    await redis.rpush(f"live:cmd:{payload.stream_id}", json.dumps(cmd, ensure_ascii=False))
    await redis.expire(f"live:cmd:{payload.stream_id}", 300)
    return {"ok": True, "msg": f"已下发切换指令到节点 {payload.target_node_id}"}
