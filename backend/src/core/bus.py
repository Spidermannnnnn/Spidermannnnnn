"""跨进程 / 跨实例事件总线（Redis Pub/Sub）。

为什么需要它：
弹幕和实时统计的连接注册表**必须**留在进程内（WebSocket 对象不能跨进程搬），
但「广播」这件事不能留在进程内——一个 4 worker 的实例里，观众 A 连在 worker1、
观众 B 连在 worker2，A 发的弹幕永远到不了 B；多实例部署后更是彻底失效。
所以正确的切分是：**连接留在本地，消息走总线**。

- 发布：``await bus.publish("danmaku", {...})`` → Redis channel ``bus:danmaku``
- 订阅：``bus.on("danmaku", handler)``，进程内一个后台协程 ``PSUBSCRIBE bus:*``，
  Redis 把消息投给所有订阅者（每个 worker / 每个实例都收到一份）。

可用性：Redis 挂掉时 publish 记 warning 直接丢弃（弹幕丢一条不影响业务），
订阅协程按 1→2→…→30s 退避重连，不阻塞启动、不抛给请求方。
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections import defaultdict
from typing import Any, Awaitable, Callable

from src.config import settings
from src.core.redis_client import get_redis

logger = logging.getLogger(__name__)

CH_PREFIX = "bus:"


class RedisBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[dict], Awaitable[None]]]] = defaultdict(list)
        self._task: asyncio.Task | None = None
        self._pubsub: Any = None
        self._stopping = False
        self.published = 0
        self.received = 0

    # ---------- 注册与发布 ----------
    def on(self, channel: str, handler: Callable[[dict], Awaitable[None]]) -> None:
        self._handlers[channel].append(handler)

    async def publish(self, channel: str, payload: dict) -> bool:
        if not getattr(settings, "BUS_ENABLED", True):
            return False
        try:
            await get_redis().publish(
                CH_PREFIX + channel, json.dumps(payload, ensure_ascii=False, default=str)
            )
            self.published += 1
            return True
        except Exception as e:  # noqa: BLE001 —— 总线上丢一条消息，比让发弹幕的请求 500 好
            logger.warning("bus publish %s failed: %s", channel, e)
            return False

    # ---------- 生命周期 ----------
    async def start(self) -> None:
        if self._task or not getattr(settings, "BUS_ENABLED", True):
            return
        self._stopping = False
        self._task = asyncio.create_task(self._run(), name="redis-bus")

    async def stop(self) -> None:
        self._stopping = True
        if self._pubsub is not None:
            with contextlib.suppress(Exception):
                await self._pubsub.aclose()
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None

    # ---------- 订阅循环 ----------
    async def _run(self) -> None:
        backoff = 1
        while not self._stopping:
            try:
                ps = get_redis().pubsub()
                await ps.psubscribe(CH_PREFIX + "*")
                self._pubsub = ps
                backoff = 1
                logger.info("bus 已订阅 %s*", CH_PREFIX)
                async for message in ps.listen():
                    if message.get("type") != "pmessage":
                        continue
                    channel = message.get("channel") or ""
                    if isinstance(channel, bytes):
                        channel = channel.decode()
                    name = channel[len(CH_PREFIX):]
                    try:
                        payload = json.loads(message.get("data") or "{}")
                    except Exception:  # noqa: BLE001
                        continue
                    self.received += 1
                    for h in list(self._handlers.get(name, ())):
                        try:
                            await h(payload)
                        except Exception as e:  # noqa: BLE001
                            logger.warning("bus handler %s failed: %s", name, e)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                if self._stopping:
                    break
                logger.warning("bus 订阅中断，%ss 后重连: %s", backoff, e)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)


bus = RedisBus()

__all__ = ["bus", "RedisBus", "CH_PREFIX"]
