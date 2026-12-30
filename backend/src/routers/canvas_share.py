# -*- coding: utf-8 -*-
"""对外画布分享口 —— 公开只读, 不 leak 租户, 带限流"""
import time
from collections import defaultdict
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from src.db.database import AsyncSessionLocal
from src.models.canvas import Canvas          # 按你 models 里真名改
from src.models.canvas_share import CanvasShare

router = APIRouter(prefix="/api/v1/canvas", tags=["canvas-share"])

_BUCKET = defaultdict(list)          # 土限流, 上生产换 redis
LIMIT, WINDOW = 30, 60


def _hit(ip: str) -> None:
    now = time.time()
    q = [t for t in _BUCKET[ip] if now - t < WINDOW]
    q.append(now)
    _BUCKET[ip] = q
    if len(q) > LIMIT:
        raise HTTPException(429, "请求过于频繁，请稍后重试")


@router.get("/share/{share_code}")
async def get_shared_canvas(share_code: str, request: Request):
    _hit(request.client.host if request.client else "?")
    async with AsyncSessionLocal() as s:
        row = (await s.execute(
            select(CanvasShare).where(CanvasShare.code == share_code)
        )).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "分享链接不存在或已失效")
        if row.expires_at is not None and row.expires_at < __import__("datetime").datetime.utcnow():
            raise HTTPException(410, "分享链接已过期")
        c = (await s.execute(select(Canvas).where(Canvas.id == row.canvas_id))).scalar_one_or_none()
        if not c:
            raise HTTPException(404, "内容已下线")
        # 🔒 只吐该吐的, 绝不回 tenant_id / user_id / 内部路径
        return {
            "title": getattr(c, "title", ""),
            "timeline": getattr(c, "timeline", None),
            "width": getattr(c, "width", None),
            "height": getattr(c, "height", None),
            "cover": getattr(c, "cover", None),
        }