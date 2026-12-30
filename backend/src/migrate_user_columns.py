"""幂等迁移：为 users 表补齐 nickname / is_active 列（PostgreSQL）。

用法（backend 目录下）：
    python -m src.migrate_user_columns
"""
import asyncio
from sqlalchemy import text
from src.db.database import engine

ALTERS = [
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS nickname VARCHAR(64)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "UPDATE users SET is_active = TRUE WHERE is_active IS NULL",
]


async def run():
    async with engine.begin() as conn:
        for ddl in ALTERS:
            await conn.execute(text(ddl))
    print("✅ users 表 nickname / is_active 列已对齐")


if __name__ == "__main__":
    asyncio.run(run())
