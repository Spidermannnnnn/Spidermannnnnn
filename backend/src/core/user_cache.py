"""
当前用户缓存（L1 进程内 + L2 Redis）。

为什么必须先做这一步：
`get_current_user` 是几乎所有接口的依赖，原实现每条请求都
  - 新开一个 AsyncSession（= 从连接池借一个连接）
  - 查一次 users 表
再叠加业务查询，等于「一次请求两次 DB 往返、两次借连接」。
压测里 50 并发只有 62 QPS、P95 2.3s，瓶颈就在这里，而不是数据库算不动。

缓存后：JWT 解码 → 内存命中（几十微秒）。L1 30s / L2 300s，用户改名、授权变更
最多延迟这么久生效；涉及敏感操作的接口如需立即生效，调用 invalidate_user()。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from sqlalchemy import select

from src.config import settings
from src.core.redis_client import get_redis
from src.db.database import AsyncSessionLocal
from src.models.user import User

_KEY = "u:{username}"
_L1: dict[str, tuple[float, "CachedUser"]] = {}
_L1_MAX = 4096  # 简单上限，防止长期运行内存无界增长


@dataclass(slots=True)
class CachedUser:
    """User 的只读投影：只带鉴权/计费会用到的字段。

    注意不要往这里加可变业务字段（余额等），余额必须走库，否则会出现扣款读到旧值。
    """

    id: int
    username: str
    is_superuser: bool = False
    is_active: bool = True
    tenant_id: int = 0

    @property
    def is_admin(self) -> bool:
        return bool(self.is_superuser)

    def __getitem__(self, key: str):
        return getattr(self, key)


def _to_cache(u: User) -> dict:
    return {
        "id": int(u.id),
        "username": u.username,
        "is_superuser": bool(u.is_superuser),
        "is_active": bool(getattr(u, "is_active", True)),
        "tenant_id": int(getattr(u, "tenant_id", 0) or 0),
    }


def _from_dict(d: dict) -> CachedUser:
    return CachedUser(
        id=int(d["id"]),
        username=d["username"],
        is_superuser=bool(d.get("is_superuser")),
        is_active=bool(d.get("is_active", True)),
        tenant_id=int(d.get("tenant_id", 0) or 0),
    )


def _l1_get(username: str) -> CachedUser | None:
    item = _L1.get(username)
    if not item:
        return None
    expire_at, user = item
    if expire_at <= time.time():
        _L1.pop(username, None)
        return None
    return user


def _l1_put(username: str, user: CachedUser) -> None:
    if len(_L1) >= _L1_MAX:
        # 极简淘汰：清掉已过期的，仍超限就整体丢弃重建（缓存丢了不影响正确性）
        now = time.time()
        for k in [k for k, (exp, _) in _L1.items() if exp <= now]:
            _L1.pop(k, None)
        if len(_L1) >= _L1_MAX:
            _L1.clear()
    _L1[username] = (time.time() + settings.USER_CACHE_L1_TTL, user)


async def _load_from_db(username: str) -> User | None:
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(User).where(User.username == username))
        return res.scalar_one_or_none()


async def get_user_cached(username: str) -> CachedUser | None:
    """按用户名取用户（含缓存）。查不到返回 None，由调用方决定报 401 还是放行。"""
    if not settings.USER_CACHE_ENABLED:
        u = await _load_from_db(username)
        return CachedUser(int(u.id), u.username, bool(u.is_superuser), bool(getattr(u, "is_active", True)), int(getattr(u, "tenant_id", 0) or 0)) if u else None

    hit = _l1_get(username)
    if hit is not None:
        return hit

    key = _KEY.format(username=username)
    redis = get_redis()
    try:
        raw = await redis.get(key)
        if raw:
            cu = _from_dict(json.loads(raw))
            _l1_put(username, cu)
            return cu
    except Exception:  # noqa: BLE001 —— Redis 挂了不能让登录态整体不可用，退化为查库
        pass

    u = await _load_from_db(username)
    if u is None:
        return None
    cu = CachedUser(int(u.id), u.username, bool(u.is_superuser), bool(getattr(u, "is_active", True)), int(getattr(u, "tenant_id", 0) or 0))
    _l1_put(username, cu)
    try:
        await redis.set(key, json.dumps(_to_cache(u)), ex=settings.USER_CACHE_TTL)
    except Exception:  # noqa: BLE001
        pass
    return cu


async def invalidate_user(username: str) -> None:
    """用户角色/租户/密码变更后调用，立即清掉两层缓存。"""
    _L1.pop(username, None)
    try:
        await get_redis().delete(_KEY.format(username=username))
    except Exception:  # noqa: BLE001
        pass


def invalidate_user_local(username: str) -> None:
    _L1.pop(username, None)
