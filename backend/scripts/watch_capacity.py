"""压测期间采样：Postgres 连接数 / Redis 客户端数的峰值。

为什么单独写：在 PowerShell 里循环起 psql 会栈溢出（实测 -1073741571），
用 asyncpg 直连采样更稳，也更快（每次 <5ms）。

用法（CWD=backend，压测同时在跑）：
  ..\\.venv\\Scripts\\python.exe scripts\\watch_capacity.py --seconds 60
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import settings  # noqa: E402


async def sample(seconds: float) -> dict:
    import asyncpg
    import redis.asyncio as aioredis

    dsn = (settings.DATABASE_URL or "").replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    rc = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    peak_total = peak_active = peak_redis = 0
    samples = 0
    t0 = time.perf_counter()
    try:
        while time.perf_counter() - t0 < seconds:
            row = await conn.fetchrow(
                "select count(*) as total, count(*) filter (where state='active') as active "
                "from pg_stat_activity where datname='dh_saas'")
            clients = int((await rc.info("clients")).get("connected_clients", 0))
            peak_total = max(peak_total, int(row["total"]))
            peak_active = max(peak_active, int(row["active"]))
            peak_redis = max(peak_redis, clients)
            samples += 1
            await asyncio.sleep(0.2)
    finally:
        await conn.close()
        await rc.aclose()
    return {"samples": samples, "db_total": peak_total, "db_active": peak_active,
            "redis_clients": peak_redis}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=60)
    args = ap.parse_args()
    res = asyncio.run(sample(args.seconds))
    print(f"采样 {res['samples']} 次：DB 峰值 total={res['db_total']} active={res['db_active']}（"
          f"预算 90 / 上限 100）；Redis 峰值 clients={res['redis_clients']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
