from fastapi import APIRouter, Depends
from src.core.auth import get_current_user
from src.models.sensitive_word import SensitiveWord
from src.db.database import AsyncSessionLocal
from sqlalchemy import select
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/sensitive", tags=["敏感词管理"])

class SensitiveWordSchema(BaseModel):
    word: str
    enable: bool = True

@router.get("/list")
async def list_words(page: int = 1, size: int = 20, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        stmt = select(SensitiveWord).offset((page-1)*size).limit(size)
        res = await sess.execute(stmt)
        data = res.scalars().all()
        return {"ok": True, "data": data}

@router.post("/add")
async def add_word(item: SensitiveWordSchema, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        w = SensitiveWord(word=item.word, enable=item.enable)
        sess.add(w)
        await sess.commit()
        return {"ok": True, "msg": "添加成功"}

@router.post("/update/{word_id}")
async def update_word(word_id: int, item: SensitiveWordSchema, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        w = await sess.get(SensitiveWord, word_id)
        if not w:
            return {"ok": False, "msg": "不存在"}
        w.word = item.word
        w.enable = item.enable
        await sess.commit()
        return {"ok": True, "msg": "更新成功"}

@router.delete("/{word_id}")
async def del_word(word_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        w = await sess.get(SensitiveWord, word_id)
        if not w:
            return {"ok": False, "msg": "不存在"}
        await sess.delete(w)
        await sess.commit()
        return {"ok": True, "msg": "删除成功"}
