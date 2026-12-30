from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from src.models.canvas import Canvas
from src.schemas.canvas import CanvasCreate, CanvasUpdate

async def create_canvas(db: AsyncSession, obj_in: CanvasCreate, user_id: int):
    db_obj = Canvas(
        name=obj_in.name,
        user_id=user_id,
        config_json=obj_in.config_json
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj

async def get_canvas(db: AsyncSession, canvas_id: int, user_id: int):
    stmt = select(Canvas).where(Canvas.id == canvas_id, Canvas.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()

async def list_canvas(db: AsyncSession, user_id: int):
    stmt = select(Canvas).where(Canvas.user_id == user_id).order_by(Canvas.id.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

async def update_canvas(db: AsyncSession, canvas_id: int, user_id: int, obj_in: CanvasUpdate):
    stmt = select(Canvas).where(Canvas.id == canvas_id, Canvas.user_id == user_id)
    res = await db.execute(stmt)
    canvas = res.scalar_one_or_none()
    if not canvas:
        return None
    if obj_in.name is not None:
        canvas.name = obj_in.name
    if obj_in.config_json is not None:
        canvas.config_json = obj_in.config_json
    await db.commit()
    await db.refresh(canvas)
    return canvas

async def delete_canvas(db: AsyncSession, canvas_id: int, user_id: int):
    stmt = delete(Canvas).where(Canvas.id == canvas_id, Canvas.user_id == user_id)
    await db.execute(stmt)
    await db.commit()
    return True

async def get_canvas_flow():
    pass
async def save_canvas_flow():
    pass
