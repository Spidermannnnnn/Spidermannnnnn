# -*- coding: utf-8 -*-
"""src/db/database.py —— 门框296/300: 照 database.py.BAK_20261213_140950 原样复活.

碑上那行 URL 一个字没改: postgresql+asyncpg://drama_app:dh_saas@127.0.0.1:5434/dh_saas
src\db\session.py / src\database.py / src\core\database.py 三个传声筒全伸手要这儿的
AsyncSessionLocal, Base, engine, get_db —— 断链就断在这, 接上它 capacity 才真销案.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from src.config import settings

_URL = os.getenv("DB_URL", 'postgresql+asyncpg://drama_app:dh_saas@127.0.0.1:5434/dh_saas').strip()
_SYNC = _URL.replace("postgresql+asyncpg://", "postgresql://").replace("+asyncpg", "")


class Base(DeclarativeBase):
    pass


_pool_size = int(settings.DB_POOL_SIZE)        # 配置真源: src/config.py ← .env(DB_POOL_SIZE)
_max_overflow = int(settings.DB_MAX_OVERFLOW)  # 配置真源: src/config.py ← .env(DB_MAX_OVERFLOW)

engine = create_async_engine(_URL, pool_pre_ping=True, pool_size=_pool_size, max_overflow=_max_overflow, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
sync_engine = create_engine(_SYNC, pool_pre_ping=True, pool_size=_pool_size, max_overflow=_max_overflow)
SessionLocal = sessionmaker(sync_engine, expire_on_commit=False)


async def get_db():
    async with AsyncSessionLocal() as s:
        try:
            yield s
            await s.commit()
        except Exception:
            await s.rollback()
            raise


def get_db_sync():
    with SessionLocal() as s:
        yield s


_POOL_NOTE = "sync_engine.pool (pool_pre_ping=True, size=%d, overflow=%d)" % (_pool_size, _max_overflow)


def pool_status() -> dict:
    """连接池水位 —— attic baks database.py:65 那位, 身子取回来了. 摸不着老实降级, 绝不抛."""
    try:
        pool = sync_engine.pool
        size = _pool_size          # 配置规格; 不读 pool.size()(运行时已建连接数)
        overflow = _max_overflow   # 配置配额; pool.overflow() 报的是"还能借几个"的剩余量, 会成负数
        procs = max(1, int(settings.DB_PROCESS_COUNT))
        max_this = size + overflow
        return {
            "engine": "sync_engine",
            "url_scheme": _SYNC.split("://")[0],
            "pool_class": type(pool).__name__,
            "size": size,
            "checked_in": pool.checkedin(),
            "checked_out": pool.checkedout(),
            "overflow": overflow,
            "max_this_process": max_this,
            "processes": procs,
            "worst_case_all_processes": max_this * procs,
            "budget_per_process": max(2, int(settings.DB_TOTAL_CONNECTION_BUDGET) // procs),
            "note": _POOL_NOTE,
        }
    except Exception as e:  # noqa: BLE001
        procs = max(1, int(settings.DB_PROCESS_COUNT))
        return {"engine": "sync_engine", "error": "%s: %s" % (type(e).__name__, e),
                "worst_case_all_processes": (_pool_size + _max_overflow) * procs,
                "note": "degraded: 摸不着池, 但没炸端点"}


__all__ = ['Base', 'engine', 'AsyncSessionLocal', 'sync_engine', 'SessionLocal',
           'get_db', 'get_db_sync', 'pool_status']