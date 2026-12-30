from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from src.models.bgm import BGM
from src.schemas.bgm import BGMCreate, BGMUpdate

async def create_bgm(db: AsyncSession, obj_in: BGMCreate, user_id: int):
    db_obj = BGM(
        user_id=user_id,
        name=obj_in.name,
        audio_url=obj_in.audio_url,
        duration=obj_in.duration,
        description=obj_in.description
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj

async def get_bgm(db: AsyncSession, bgm_id: int, user_id: int):
    stmt = select(BGM).where(BGM.id == bgm_id, BGM.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()

async def list_bgms(db: AsyncSession, user_id: int):
    stmt = select(BGM).where(BGM.user_id == user_id).order_by(BGM.id.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

list_bgm = list_bgms

async def update_bgm(db: AsyncSession, bgm_id: int, user_id: int, obj_in: BGMUpdate):
    stmt = select(BGM).where(BGM.id == bgm_id, BGM.user_id == user_id)
    res = await db.execute(stmt)
    item = res.scalar_one_or_none()
    if not item:
        return None
    if obj_in.name is not None:
        item.name = obj_in.name
    if obj_in.audio_url is not None:
        item.audio_url = obj_in.audio_url
    if obj_in.duration is not None:
        item.duration = obj_in.duration
    if obj_in.description is not None:
        item.description = obj_in.description
    await db.commit()
    await db.refresh(item)
    return item

async def delete_bgm(db: AsyncSession, bgm_id: int, user_id: int):
    stmt = delete(BGM).where(BGM.id == bgm_id, BGM.user_id == user_id)
    await db.execute(stmt)
    await db.commit()
    return True
