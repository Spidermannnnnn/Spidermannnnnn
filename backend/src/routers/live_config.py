from fastapi import APIRouter, Depends
from src.core.auth import get_current_user
from src.models.live_config import LiveConfig
from src.db.database import AsyncSessionLocal
from sqlalchemy import select
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/live/config", tags=["直播限流配置"])

class ConfigSchema(BaseModel):
    key: str
    value: str
    remark: str=""

@router.get("/list")
async def get_config_list(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(LiveConfig))
        return {"ok":True, "data":res.scalars().all()}

@router.post("/save")
async def save_config(item: ConfigSchema, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        stmt = select(LiveConfig).where(LiveConfig.key == item.key)
        row = (await sess.execute(stmt)).scalar_one_or_none()
        if row:
            row.value = item.value
            row.remark = item.remark
        else:
            row = LiveConfig(key=item.key, value=item.value, remark=item.remark)
            sess.add(row)
        await sess.commit()
        return {"ok":True, "msg":"保存成功"}
