# -*- coding: utf-8 -*-
"""回调 nonce 去重 —— Redis 主从，内存兜底

多 worker / 多实例下进程内 set 各存各的，同一请求打不同进程就能重放。
Redis SETNX 原子判重是唯一真相；Redis 真挂了才降级到内存并告警。

⚠️ decode_responses=True 时 SETNX 命中已有 key 返回 None（不是 False），
   这属于「重复」而非「故障」—— 别把它当 Redis 挂了。
"""
import logging
import threading
import time

logger = logging.getLogger("nonce")

_REDIS_KEY_PREFIX = "cb:nonce:"
_local_seen = {}
_local_lock = threading.Lock()
_local_max = 10000
_redis_warned = False


def _get_client():
    """拿 Redis 客户端。拿不到返回 None → 走内存兜底。"""
    try:
        from src.core.redis import get_redis
        return get_redis()
    except Exception:
        pass
    try:
        import redis
        from src.config import settings
        return redis.from_url(settings.REDIS_URL, decode_responses=True)
    except Exception:
        return None


def check_and_mark(nonce, ttl):
    """返回 (是否放行, 原因)。True = 首次见到该 nonce。"""
    if not nonce:
        return False, "missing nonce"

    key = f"{_REDIS_KEY_PREFIX}{nonce}"
    global _redis_warned

    client = _get_client()
    import logging as _l
    _l.getLogger('nonce').error(
        'DIAG client=%%r module=%%s kwargs=%%s',
        type(client).__name__, type(client).__module__,
        (getattr(client, 'connection_pool', None) and
         getattr(client.connection_pool, 'connection_kwargs', None)),
    )
    if client is not None:
        try:
            ok = client.set(key, "1", nx=True, ex=ttl)
            # True/"OK" = 首次写入; None/False = key 已存在(重复); 其余抛异常
            if ok in (True, 1, "OK"):
                return True, "ok"
            if ok is None or ok is False:
                return False, "duplicate nonce"
            raise RuntimeError(f"redis set 返回异常: {ok!r}")
        except Exception as e:
            if not _redis_warned:
                logger.error("Redis 不可用，nonce 降级到进程内 set: %s", e)
                _redis_warned = True

    # ---- 降级：仅单 worker 可靠 ----
    now = time.time()
    with _local_lock:
        exp = _local_seen.get(nonce)
        if exp is not None and exp > now:
            return False, "duplicate nonce"
        if len(_local_seen) > _local_max:
            for k in [k for k, v in _local_seen.items() if v <= now][:_local_max // 3]:
                _local_seen.pop(k, None)
        _local_seen[nonce] = now + ttl
    return True, "ok(degraded)"
