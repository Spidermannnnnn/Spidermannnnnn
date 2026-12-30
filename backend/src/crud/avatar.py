from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from src.models.avatar import Avatar
from src.schemas.avatar import AvatarCreate, AvatarUpdate

async def create_avatar(db: AsyncSession, obj_in: AvatarCreate, user_id: int):
    db_obj = Avatar(
        user_id=user_id,
        name=obj_in.name,
        image_url=obj_in.image_url
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj

async def get_avatar(db: AsyncSession, avatar_id: int, user_id: int):
    stmt = select(Avatar).where(Avatar.id == avatar_id, Avatar.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()

async def list_avatars(db: AsyncSession, user_id: int):
    stmt = select(Avatar).where(Avatar.user_id == user_id).order_by(Avatar.id.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

list_avatar = list_avatars

async def update_avatar(db: AsyncSession, avatar_id: int, user_id: int, obj_in: AvatarUpdate):
    stmt = select(Avatar).where(Avatar.id == avatar_id, Avatar.user_id == user_id)
    res = await db.execute(stmt)
    item = res.scalar_one_or_none()
    if not item:
        return None
    if obj_in.name is not None:
        item.name = obj_in.name
    if obj_in.image_url is not None:
        item.image_url = obj_in.image_url
    await db.commit()
    await db.refresh(item)
    return item

async def delete_avatar(db: AsyncSession, avatar_id: int, user_id: int):
    stmt = select(Avatar).where(Avatar.id == avatar_id, Avatar.user_id == user_id)
    res = await db.execute(stmt)
    item = res.scalar_one_or_none()
    if item is None:
        return None
    await db.delete(item)
    await db.commit()
    return item
