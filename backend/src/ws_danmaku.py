"""直播弹幕 WebSocket（跨进程/跨实例广播）

改造要点（为什么要动它）：
1. 原来连接之间**根本没有广播**：观众 A 发的弹幕只回 ACK 给 A，其他观众收不到；
   写进 Redis 的 ``live:<id>:danmaku`` 列表也没有任何读取方。现在收到合法弹幕后
   走事件总线 ``bus:danmaku``，每个 worker / 每个实例本地订阅后推给自己的连接。
2. 原来模块级 ``aioredis.from_url(...)`` + ``finally: await redis.close()``：
   任意一个观众断开就会把**共享连接池**关掉，后续所有弹幕写入报错。
   现在统一用 ``get_redis()`` 单例，断开时只从本地注册表摘除，不碰连接池。
3. 连接注册表 ``LOCAL_CONNS`` 仍然留在进程内——WebSocket 对象本来就不能跨进程搬，
   「无状态」指的是广播不依赖进程内状态，不是把连接塞进 Redis。
"""
import asyncio
import json
import random
import time

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select

from src.config import settings
from src.core.bus import bus
from src.core.live_config_helper import get_live_cfg
from src.core.rate_limit import RedisSlideWindowLimiter, RoomGlobalLimiter
from src.core.redis_client import get_redis
from src.core.sensitive_filter import replace_sensitive
from src.db.database import AsyncSessionLocal
from src.models.danmaku_blacklist import DanmakuBlacklist

# 抖动模拟配置（仅调试用，生产应为 0）
SIMULATE_LATENCY_MS = 0
SIMULATE_JITTER_MS = 0
SIMULATE_DROP_RATE = 0.0

CH_DANMAKU = "danmaku"

# stream_id -> 本进程内的连接集合。只存本进程，跨进程靠总线。
LOCAL_CONNS: dict[int, set[WebSocket]] = {}
CONN_LOCK = asyncio.Lock()

_redis = get_redis()
user_limiter = RedisSlideWindowLimiter(_redis)
room_limiter = RoomGlobalLimiter(_redis)


async def get_black_words():
    async with AsyncSessionLocal() as sess:
        rows = await sess.execute(select(DanmakuBlacklist.word))
        return {r[0] for r in rows.all()}


async def _on_bus_danmaku(payload: dict) -> None:
    """收到总线上的弹幕 → 推给本进程里订阅了这个直播间的连接。"""
    stream_id = int(payload.get("stream_id") or 0)
    async with CONN_LOCK:
        conns = list(LOCAL_CONNS.get(stream_id, ()))
    if not conns:
        return
    msg = {
        "type": "danmaku",
        "stream_id": stream_id,
        "uid": payload.get("uid"),
        "text": payload.get("text", ""),
        "color": payload.get("color", "#ffffff"),
        "emoji": payload.get("emoji", ""),
        "ts": payload.get("ts"),
        "via": payload.get("via"),   # 哪个实例/worker 收下的这条弹幕，排查跨实例问题用
    }
    dead = []
    for ws in conns:
        try:
            await ws.send_json(msg)
        except Exception:  # noqa: BLE001 —— 连接已断，稍后统一摘除
            dead.append(ws)
    if dead:
        async with CONN_LOCK:
            for ws in dead:
                LOCAL_CONNS.get(stream_id, set()).discard(ws)


bus.on(CH_DANMAKU, _on_bus_danmaku)


async def ws_danmaku_endpoint(ws: WebSocket, stream_id: int):
    await ws.accept()
    async with CONN_LOCK:
        LOCAL_CONNS.setdefault(stream_id, set()).add(ws)

    black_words = await get_black_words()
    # 动态读取限流配置
    DANMAKU_MAX = await get_live_cfg("danmaku_user_max", 5)
    DANMAKU_WINDOW = await get_live_cfg("danmaku_user_window", 10)
    ROOM_GLOBAL_MAX = await get_live_cfg("danmaku_room_max", 20)
    ROOM_GLOBAL_WINDOW = await get_live_cfg("danmaku_room_window", 1)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                payload = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue
            uid = payload.get("uid", f"ip:{ws.client.host if ws.client else 'unknown'}")
            text = (payload.get("text") or "").strip()
            color = payload.get("color", "#ffffff")
            emoji = payload.get("emoji", "")
            if not text and not emoji:
                continue

            # 黑名单拦截
            if any(bw in text for bw in black_words):
                await ws.send_json({"type": "blocked", "msg": "内容违规"})
                continue

            # 敏感词替换脱敏
            text = await replace_sensitive(text)

            # 单用户限流
            ok_user, cnt_user = await user_limiter.check(f"u:{uid}", DANMAKU_MAX, DANMAKU_WINDOW)
            if not ok_user:
                await ws.send_json({"type": "rate_limit", "msg": "发送太快，请稍后", "current": cnt_user})
                continue

            # 全局 QPS 限流（按直播间，Redis 计数，多实例共享同一个桶）
            ok_global, cnt_global = await room_limiter.check(
                f"room:{stream_id}", ROOM_GLOBAL_MAX, ROOM_GLOBAL_WINDOW
            )
            if not ok_global:
                await ws.send_json({"type": "room_limit", "msg": "直播间弹幕过载"})
                continue

            # 弱网模拟
            if SIMULATE_DROP_RATE > 0 and random.random() < SIMULATE_DROP_RATE:
                continue
            delay = SIMULATE_LATENCY_MS + random.randint(-SIMULATE_JITTER_MS, SIMULATE_JITTER_MS)
            if delay > 0:
                await asyncio.sleep(max(0, delay) / 1000)

            ts = time.time()
            msg = {"uid": uid, "text": text, "color": color, "emoji": emoji, "ts": ts}

            # 保留列表：作为「回放/新观众补历史」的原料，即使暂时没有读取方也别删
            queue_key = f"live:{stream_id}:danmaku"
            try:
                await _redis.rpush(queue_key, json.dumps(msg))
                await _redis.ltrim(queue_key, -500, -1)   # 只留最近 500 条，避免列表无限长
                await _redis.expire(queue_key, 600)
            except Exception:  # noqa: BLE001
                pass

            # 跨进程广播：本进程的连接也会经总线收到（不再各写一遍，避免重复推送逻辑两套）
            await bus.publish(CH_DANMAKU, {**msg, "stream_id": stream_id, "via": settings.INSTANCE_TAG})

            await ws.send_json({"type": "ok", "text": text, "color": color, "emoji": emoji, "ts": ts})
    except WebSocketDisconnect:
        pass
    finally:
        async with CONN_LOCK:
            s = LOCAL_CONNS.get(stream_id)
            if s:
                s.discard(ws)
                if not s:
                    LOCAL_CONNS.pop(stream_id, None)
