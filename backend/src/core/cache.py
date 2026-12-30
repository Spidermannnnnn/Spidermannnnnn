"""
热点读缓存（版本号命名空间失效）。

为什么不直接 del 具体 key：
读侧 key 由「过滤条件组合」决定（status+page+size+keyword…），组合是开放集合，
逐个删不现实、SCAN 删又会在 Redis 上打出大延迟。所以每个命名空间挂一个版本号，
写入时 INCR 版本号，旧版本的 key 全部自然失效（靠 TTL 回收），读侧永远按当前版本拼 key。

用法：
    from src.core.cache import cached_json, bump_namespace

    @router.get("/drama/list")
    async def drama_list(...):
        async def _load():
            ...查库...
            return payload
        return await cached_json("drama", f"list:{status}:{page}:{size}", _load, ttl=30)

    # 剧目增删改后
    await bump_namespace("drama")
"""
from __future__ import annotations

import json
from typing import Any, Awaitable, Callable

from src.config import settings
from src.core.redis_client import get_redis

VER_KEY = "c:v:{ns}"
DATA_KEY = "c:{ns}:{ver}:{key}"


async def _version(ns: str) -> str:
    try:
        v = await get_redis().get(VER_KEY.format(ns=ns))
        return v or "0"
    except Exception:  # noqa: BLE001
        return "0"


async def bump_namespace(ns: str) -> None:
    """内容变更后调用：整命名空间失效。"""
    try:
        await get_redis().incr(VER_KEY.format(ns=ns))
    except Exception:  # noqa: BLE001 —— 缓存失效失败只影响新鲜度，不能让写请求失败
        pass


async def cache_get(ns: str, key: str) -> Any | None:
    try:
        raw = await get_redis().get(DATA_KEY.format(ns=ns, ver=await _version(ns), key=key))
        return json.loads(raw) if raw else None
    except Exception:  # noqa: BLE001
        return None


async def cache_set(ns: str, key: str, value: Any, ttl: int | None = None) -> None:
    try:
        await get_redis().set(
            DATA_KEY.format(ns=ns, ver=await _version(ns), key=key),
            json.dumps(value, ensure_ascii=False, default=str),
            ex=ttl or settings.READ_CACHE_TTL,
        )
    except Exception:  # noqa: BLE001
        pass


async def extend_cache(ns: str, key: str, ttl: int) -> bool:
    """给已存在的缓存续期（热点降级用：把回源频率从「按 READ_CACHE_TTL」拉长到热点 TTL）。

    返回 False 表示 key 当前不存在（那就让调用方按普通 TTL 回源一次），
    或者 Redis 不可用。
    """
    try:
        rc = get_redis()
        k = DATA_KEY.format(ns=ns, ver=await _version(ns), key=key)
        return bool(await rc.expire(k, ttl))
    except Exception:  # noqa: BLE001
        return False


async def cached_json(
    ns: str,
    key: str,
    loader: Callable[[], Awaitable[Any]],
    ttl: int | None = None,
) -> Any:
    """先读缓存，未命中执行 loader 并回填。缓存层整体不可用时不阻塞请求，直接走 loader。"""
    if not settings.READ_CACHE_ENABLED:
        return await loader()
    hit = await cache_get(ns, key)
    if hit is not None:
        return hit
    value = await loader()
    if value is not None:
        await cache_set(ns, key, value, ttl)
    return value
