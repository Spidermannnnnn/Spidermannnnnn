"""数据库迁移入口（alembic 接管建表，不再使用 metadata.create_all 梭子）。

用法：
    python -m src.bootstrap            # 等价于 alembic upgrade head
    alembic upgrade head               # 直接命令行升级到最新 revision
    alembic revision --autogenerate -m "xxx"   # 按模型差异生成新 revision

说明：
    历史上这里直接 `Base.metadata.create_all` 梭表，不补列、不记版本；
    现统一由 alembic 管理：env.py 收集全量模型到主 Base.metadata，
    新表/新列一律走 revision，启动前执行 `alembic upgrade head`。
"""
import subprocess
import sys
from pathlib import Path

from src.config import settings


def main() -> None:
    backend_root = Path(__file__).parent.parent
    cmd = [sys.executable, "-m", "alembic", "upgrade", "head"]
    print(f"[bootstrap] 执行 alembic 升级（DB={settings.DB_NAME}@{settings.DB_HOST}:{settings.DB_PORT}）")
    result = subprocess.run(cmd, cwd=str(backend_root), check=False)
    if result.returncode != 0:
        raise SystemExit(f"[bootstrap] alembic upgrade head 失败，退出码 {result.returncode}")
    print("[bootstrap] 数据库迁移完成")


if __name__ == "__main__":
    main()
