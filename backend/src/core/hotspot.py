"""单剧目热点识别与降级（4.6 热点降级）

问题：一部剧突然被推上热门，详情接口 QPS 会从一个长尾剧目瞬间变成全站第一。
限流是按「身份」算的，挡不住「几十万真实用户同时看同一部剧」——那是合法流量，
只能降级，不能拒绝。

做法（最小可用、不引入新组件）：
- 每次详情读打一次计数 ``hot:drama:<id>:<60s 窗口>``（INCR + EXPIRE，一条 pipeline）；
- 超过 ``HOTSPOT_DRAMA_QPM``（默认 500 次/分钟）即判定为热点；
- 热点期间把该剧详情快照的 TTL 从 ``READ_CACHE_TTL``（30s）拉到 ``HOTSPOT_CACHE_TTL``
  （600s），并且**每次命中都续期**——DB 回源频率从 2 次/分钟降到 0.1 次/分钟，
  剧目内容本来就低频变更（编辑后 bump_namespace 会立刻失效，所以不会读到旧数据）；
- 响应带 ``X-Hotspot: 1``，方便入口层/CDN 做二次决策（比如把该剧的详情路由到
  独立的缓存集群，或直接 302 到预生成的静态快照——后者尚未实现）。

为什么不用「滑动窗口」：热点判定只需要量级，固定窗口省一次 Redis 往返，
而且窗口边界抖动最多让判定晚 60s，对降级没有实质影响。

Redis 不可用时全部 fail-open（当作非热点），热点识别绝不能变成新的故障点。
"""
from __future__ import annotations

import logging

from src.config import settings
from src.core.redis_client import get_redis

logger = logging.getLogger(__name__)

HOT_KEY = "hot:{scope}:{key}:{win}"


def _window() -> int:
    import time

    return int(time.time() // 60)


async def note_hit(scope: str, key: str) -> int:
    """记一次访问，返回当前窗口内的累计次数（失败返回 0）。"""
    try:
        rc = get_redis()
        k = HOT_KEY.format(scope=scope, key=key, win=_window())
        pipe = rc.pipeline()
        pipe.incr(k)
        pipe.expire(k, 180)
        res = await pipe.execute()
        return int(res[0] or 0)
    except Exception as e:  # noqa: BLE001
        logger.warning("hotspot note_hit failed: %s", e)
        return 0


async def counter(scope: str, key: str) -> int:
    try:
        return int(await get_redis().get(HOT_KEY.format(scope=scope, key=key, win=_window())) or 0)
    except Exception:  # noqa: BLE001
        return 0


def threshold() -> int:
    return int(getattr(settings, "HOTSPOT_DRAMA_QPM", 500))


async def is_hot(scope: str, key: str) -> bool:
    if not getattr(settings, "HOTSPOT_ENABLED", True):
        return False
    return await counter(scope, key) > threshold()


__all__ = ["note_hit", "counter", "is_hot", "threshold", "HOT_KEY"]
