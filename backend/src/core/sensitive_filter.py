from src.models.sensitive_word import SensitiveWord
from src.db.database import AsyncSessionLocal
from sqlalchemy import select
import re

async def load_sensitive_words() -> list[str]:
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(SensitiveWord.word).where(SensitiveWord.enable == True))
        return [row[0] for row in res.all()]

async def replace_sensitive(text: str) -> str:
    if not text:
        return text
    words = await load_sensitive_words()
    for w in words:
        if not w.strip():
            continue
        star = "*" * len(w)
        text = re.sub(re.escape(w), star, text, flags=re.IGNORECASE)
    return text


# 需要做内容审核的文本字段
TEXT_KEYS = {"text", "script", "subtitle", "content", "title", "label", "desc", "description", "remark"}


async def sanitize_data(value):
    """递归清洗画布/剧本等结构化数据中的用户文本，统一做敏感词脱敏。"""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if isinstance(item, str) and key in TEXT_KEYS:
                cleaned[key] = await replace_sensitive(item)
            else:
                cleaned[key] = await sanitize_data(item)
        return cleaned
    if isinstance(value, list):
        return [await sanitize_data(item) for item in value]
    return value
