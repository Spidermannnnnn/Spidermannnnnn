from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.db.database import AsyncSessionLocal
from src.models.user import User
from src.models.role import Role
from src.models.user_role import UserRole
from src.core.auth import get_current_user

async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess

async def has_permission(perm: str, db: AsyncSession, user_id: int):
    res = await db.execute(
        select(Role).join(UserRole).where(UserRole.user_id == user_id)
    )
    roles = res.scalars().all()
    for r in roles:
        if perm in r.permissions or "*" in r.permissions:
            return True
    return False

def require_permission(perm: str):
    async def wrapper(
        db: AsyncSession = Depends(get_db),
        user = Depends(get_current_user)
    ):
        ok = await has_permission(perm, db, user.id)
        if not ok:
            raise HTTPException(status_code=403, detail="无权限")
        return user
    return wrapper
