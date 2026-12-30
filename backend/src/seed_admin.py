import os
"""幂等初始化：内置角色 + 超级管理员账号 + 钱包。

用法（容器内）：python -m src.seed_admin
重复执行不会重复建号；已存在的 admin 不重置密码（除非传 --reset-password）。
"""
import argparse
import asyncio
import secrets
import string
from decimal import Decimal

from sqlalchemy import select

from src.core.security import get_password_hash
from src.db.database import AsyncSessionLocal
from src.models.role import Role
from src.models.user import User
from src.models.user_role import UserRole
from src.models.wallet import Wallet

ALPHABET = string.ascii_letters + string.digits
ADMIN_ROLE = "全局管理员"
NORMAL_ROLE = "普通用户"


def gen_password() -> str:
    while True:
        pwd = "".join(secrets.choice(ALPHABET) for _ in range(12))
        if any(c.isalpha() for c in pwd) and any(c.isdigit() for c in pwd):
            return pwd


async def ensure_roles(db) -> tuple[Role, Role]:
    admin_role = await db.scalar(select(Role).where(Role.name == ADMIN_ROLE))
    if admin_role is None:
        admin_role = Role(name=ADMIN_ROLE, is_global=True, permissions=["*"])
        db.add(admin_role)
        await db.flush()
    normal_role = await db.scalar(select(Role).where(Role.name == NORMAL_ROLE))
    if normal_role is None:
        normal_role = Role(name=NORMAL_ROLE, is_global=True, permissions=[])
        db.add(normal_role)
        await db.flush()
    return admin_role, normal_role


async def main(reset_password: bool = False) -> None:
    pwd = gen_password()
    async with AsyncSessionLocal() as db:
        admin_role, _ = await ensure_roles(db)

        admin = await db.scalar(select(User).where(User.username == "admin"))
        created = False
        if admin is None:
            admin = User(
                username="admin",
                password_hash=get_password_hash(pwd),
                nickname="管理员",
                is_superuser=True,
                is_active=True,
            )
            db.add(admin)
            await db.flush()
            created = True
        elif reset_password:
            admin.password_hash = get_password_hash(pwd)
            admin.is_active = True
            admin.is_superuser = True
            await db.flush()
        else:
            pwd = None  # 已存在且未要求重置，不回显密码

        # 角色绑定
        if admin is not None:
            existing = (await db.execute(
                select(UserRole).where(UserRole.user_id == admin.id)
            )).scalars().all()
            if not existing:
                db.add(UserRole(user_id=admin.id, role_id=admin_role.id))

            # 钱包
            wallet = await db.scalar(
                select(Wallet).where(Wallet.user_id == admin.id)
            )
            if wallet is None:
                _bal = Decimal(os.getenv("SEED_ADMIN_BALANCE", "0"))
                db.add(Wallet(tenant_id=int(getattr(admin, "tenant_id", 0) or 0), user_id=admin.id, balance=_bal))
        await db.commit()

    if created:
        print(f"ADMIN_CREATED username=admin password={pwd}")
    elif reset_password:
        print(f"ADMIN_PASSWORD_RESET username=admin password={pwd}")
    else:
        print("ADMIN_EXISTS username=admin (未改动密码)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(reset_password=args.reset_password))
