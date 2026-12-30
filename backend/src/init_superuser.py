"""创建初始管理员账号。

用法（首次部署执行一次）：
    ADMIN_PASSWORD='强密码' python -m src.init_superuser

账号已存在但忘记密码时，强制重置：
    ADMIN_PASSWORD='新强密码' python -m src.init_superuser --force
"""
import asyncio
import os
import sys

from sqlalchemy import select

from src.core.security import get_password_hash
from src.db.database import AsyncSessionLocal
from src.models.user import User


async def main() -> None:
    username = os.getenv("ADMIN_USERNAME", "admin").strip()
    password = os.getenv("ADMIN_PASSWORD", "")
    force = "--force" in sys.argv
    if len(password) < 10:
        raise SystemExit("请通过 ADMIN_PASSWORD 设置至少 10 位的管理员密码")

    async with AsyncSessionLocal() as sess:
        existing = await sess.scalar(select(User).where(User.username == username))
        if existing:
            if not force:
                print(f"管理员 {username} 已存在，跳过创建（重置密码请加 --force）")
                return
            existing.password_hash = get_password_hash(password)
            existing.is_superuser = True
            existing.is_active = True
            await sess.commit()
            # 用户缓存（L1 内存 + Redis）里存的是旧的租户/权限投影，
            # 不清掉会出现「库已经改了、接口还按旧数据判租户」的诡异现象
            from src.core.user_cache import invalidate_user

            await invalidate_user(username)
            print(f"管理员 {username} 密码已重置")
            return
        sess.add(
            User(
                username=username,
                password_hash=get_password_hash(password),
                is_superuser=True,
            )
        )
        await sess.commit()
        print(f"管理员 {username} 创建成功")


if __name__ == "__main__":
    asyncio.run(main())
