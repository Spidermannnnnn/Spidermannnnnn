"""限流与租户并发配额

三层：
1. ``RedisSlideWindowLimiter`` —— 精确滑动窗口，用于弹幕这种「必须严格」的场景；
2. ``ApiRateLimiter`` —— 固定窗口计数器，接口层用，一次 pipeline 两三条命令；
3. 租户并发配额（``check_tenant_limit`` / ``release_tenant_task``）—— 限制单个租户同时跑几个渲染任务。

为什么接口层不用滑动窗口：
滑动窗口每次要 ZREMRANGEBYSCORE + ZADD + ZCARD + EXPIRE，在 5 万 QPS 下单键的 zset 会长到窗口内请求数那么大，
内存和 CPU 都不划算。固定窗口只需要 INCR + EXPIRE，key 里带窗口序号，天然不会无限增长。
代价是窗口边界处允许 2 倍突发，对「保护下游」这个目的完全够用。

所有限流都 **fail-open**：Redis 出错时放行并记日志。限流是为了保护系统，
不能反过来变成「Redis 抖一下全站 429」的新故障点。
"""

import hashlib
import logging
import time

import redis.asyncio as aioredis

from src.config import settings
from src.core.redis_client import get_redis

logger = logging.getLogger(__name__)

# 租户任务计数的兜底 TTL：进程崩溃时不会永久占着配额
_TENANT_TASK_TTL = 6 * 3600


class RedisSlideWindowLimiter:
    def __init__(self, redis: aioredis.Redis, prefix: str = "rate:danmaku"):
        self.redis = redis
        self.prefix = prefix
        self._seq = 0

    async def check(self, uid: str, max_count: int, window_sec: int) -> tuple[bool, int]:
        key = f"{self.prefix}:{uid}"
        now = time.time()
        expire_ts = now - window_sec
        # 同一时刻的两次写入必须能区分，原来用 id(now) 在 time.time() 复用对象时会撞车
        self._seq += 1
        member = f"{now}-{self._seq}"
        pipe = self.redis.pipeline()
        pipe.zremrangebyscore(key, 0, expire_ts)
        pipe.zadd(key, {member: now})
        pipe.zcard(key)
        pipe.expire(key, window_sec + 5)
        _, _, cnt, _ = await pipe.execute()
        return cnt <= max_count, cnt


class RoomGlobalLimiter(RedisSlideWindowLimiter):
    """全局直播间 QPS 限流器"""

    def __init__(self, redis: aioredis.Redis):
        super().__init__(redis, prefix="rate:room_global")


class ApiRateLimiter:
    """接口层固定窗口限流。

    key 结构：``rl:<bucket>:<identity>:<window_index>``
    - bucket：read / write（GET/HEAD/OPTIONS 算读，其余算写）
    - identity：登录用户 u:<token 摘要>，匿名 ip:<客户端 IP>
    - window_index：``int(now / window)``，换窗口自动换 key，计数不会无限增长

    返回 (allowed, remaining, retry_after)，Redis 异常时返回 (True, limit, 0) 并记日志。
    """

    def __init__(self, window: int | None = None):
        self.window = int(window or getattr(settings, "RATE_LIMIT_WINDOW", 60))

    async def hit(self, identity: str, bucket: str, limit: int, global_limit: int | None = None) -> tuple[bool, int, int]:
        window = self.window
        now = time.time()
        win_idx = int(now // window)
        retry_after = max(1, int(window - (now % window)))
        key = f"rl:{bucket}:{identity}:{win_idx}"
        gkey = f"rl:g:{bucket}:{win_idx}"
        try:
            pipe = get_redis().pipeline()
            pipe.incr(key)
            pipe.expire(key, window + 10)
            if global_limit:
                pipe.incr(gkey)
                pipe.expire(gkey, window + 10)
            vals = await pipe.execute()
        except Exception as exc:  # noqa: BLE001
            logger.warning("限流计数失败，放行（fail-open）: %s", exc)
            return True, limit, 0

        cnt = int(vals[0])
        over = cnt > limit
        if global_limit:
            gcnt = int(vals[2])
            over = over or gcnt > global_limit
        remaining = max(0, limit - cnt)
        return (not over), remaining, (0 if not over else retry_after)


# ---------------------------------------------------------------- 租户并发配额


async def check_tenant_limit(tenant_id, max_concurrent: int = 3) -> bool:
    """尝试占用一个租户任务名额；超限返回 False。

    租户自定义上限优先读 Redis 的 ``tenant:limit:<id>``（由 /scheduler/set_limit 写入），
    没有则用调用方传入的默认值。
    """
    try:
        rc = get_redis()
        custom = await rc.get(f"tenant:limit:{tenant_id}")
        limit = int(custom) if custom else int(max_concurrent)
        key = f"tenant:task:{tenant_id}"
        used = int(await rc.incr(key))
        await rc.expire(key, _TENANT_TASK_TTL)
        if used > limit:
            await rc.decr(key)
            logger.info("租户 %s 并发任务已达上限 %s，拒绝本次提交", tenant_id, limit)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("租户配额检查失败，放行（fail-open）: %s", exc)
        return True


async def release_tenant_task(tenant_id) -> None:
    """任务结束后归还名额（计数不会被减成负数）。"""
    try:
        rc = get_redis()
        key = f"tenant:task:{tenant_id}"
        if int(await rc.get(key) or 0) > 0:
            await rc.decr(key)
    except Exception as exc:  # noqa: BLE001
        logger.warning("归还租户名额失败: %s", exc)


async def tenant_task_usage(tenant_id) -> int:
    try:
        return int(await get_redis().get(f"tenant:task:{tenant_id}") or 0)
    except Exception:  # noqa: BLE001
        return 0


# 兼容旧代码：`from src.core.rate_limit import redis_client`
redis_client = get_redis()


__all__ = [
    "RedisSlideWindowLimiter",
    "RoomGlobalLimiter",
    "ApiRateLimiter",
    "check_tenant_limit",
    "release_tenant_task",
    "tenant_task_usage",
    "redis_client",
]
