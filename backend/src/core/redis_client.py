"""
全局 Redis 单例。

原来各处都在模块顶或函数里 `aioredis.from_url(...)`，等于每次调用都新建一个连接池：
连接数会被放大到「请求数 × 每池连接数」，在压测里表现为 Redis 端 connection refused / 超时。
这里统一成一个进程级单例，连接池大小可配。
"""
import logging

import redis.asyncio as aioredis
from src.config import settings

logger = logging.getLogger(__name__)

_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _client
    if _client is None:
        max_conns = int(getattr(settings, "REDIS_MAX_CONNECTIONS", 20))
        logger.info("[redis] 单进程池上限 %s 条（%s 进程合计 %s）",
                    max_conns, getattr(settings, "DB_PROCESS_COUNT", 4),
                    max_conns * int(getattr(settings, "DB_PROCESS_COUNT", 4)))
        _client = aioredis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=3,
            health_check_interval=30,
            retry_on_timeout=True,
            max_connections=max_conns,
        )
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        try:
            await _client.aclose()
        except Exception:  # noqa: BLE001
            pass
        _client = None


async def redis_healthy() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:  # noqa: BLE001
        return False
