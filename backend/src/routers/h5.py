"""H5 分享页数据：按 CPS 推广码反查剧本，给分享落地页用。

原实现有两个坑：
1. 直接 return SQLAlchemy 对象，FastAPI 序列化时会把 ``_sa_instance_state`` 一起编码，
   容易 500；这里改成显式字段 dict。
2. ``click_count += 1`` 是「读-改-写」，同一推广码被分享出去后并发点进来会丢计数；
   改成数据库侧原子自增。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.database import AsyncSessionLocal
from src.models.cps import CpsLink
from src.models.script import Script

router = APIRouter(tags=["H5 分享页"])


async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess


def _iso(v) -> str | None:
    if v is None:
        return None
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def _script_row(s: Script) -> dict:
    return {
        "id": s.id,
        "title": s.title,
        "topic": s.topic,
        "style": s.style,
        "ep_count": s.ep_count,
        # 分享页只给正文，不回 user_id / tenant_id 这类内部字段
        "content": (s.content or "")[:4000],
        "created_at": _iso(s.created_at),
    }


@router.get("/h5/play")
async def h5_play(script_id: int | None = None, cps: str | None = None, db: AsyncSession = Depends(get_db)):
    if not script_id and not cps:
        raise HTTPException(400, "script_id 与 cps 至少给一个")
    cps_row = None
    if cps:
        cps_row = (await db.execute(select(CpsLink).where(CpsLink.code == cps))).scalars().first()
        if cps_row:
            # 原子自增：并发点击不丢数
            await db.execute(
                update(CpsLink).where(CpsLink.id == cps_row.id).values(click_count=CpsLink.click_count + 1)
            )
            await db.commit()
            if cps_row.target_script_id:
                script_id = cps_row.target_script_id
    if not script_id:
        raise HTTPException(404, "推广码未绑定剧本")
    script = (await db.execute(select(Script).where(Script.id == script_id))).scalars().first()
    if not script:
        raise HTTPException(404, "剧本不存在")
    return {
        "script": _script_row(script),
        "cps_link": {"code": cps_row.code, "promoter_id": cps_row.promoter_id} if cps_row else None,
    }


@router.get("/h5/live")
async def h5_live(stream_key: str):
    return {"stream_key": stream_key, "rtmp_url": f"rtmp://127.0.0.1:1935/live/{stream_key}"}
