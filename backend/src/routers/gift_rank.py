from src.core.live_guard import guard_key
from src.core.auth import get_current_user
from fastapi import HTTPException, APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from src.db.database import AsyncSessionLocal
from src.models.gift import Gift, GiftRecord
from src.core.rbac import require_permission
import json
import datetime

router = APIRouter()
async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess

# 礼物列表
@router.get("/gift/list")
async def gift_list(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Gift))
    return {"data": res.scalars().all()}

# 送礼接口
@router.post("/gift/send")
async def send_gift(
    stream_key: str,
    gift_id: int,
    count: int,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user),
    user_id: int | None = None,
):
    # ★ 谁登录谁送礼：user_id 只当「被检举对象」，绝不拿它当扣款主体
    if user_id is not None and int(user_id) != int(user.id):
        raise HTTPException(403, "cannot send gift as another user")
    me_u = int(user.id)
    stream_key = guard_key(stream_key)
    if count <= 0 or count > 999:
        raise HTTPException(400, "bad count: 1-999")
    g = await db.execute(select(Gift).where(Gift.id == gift_id))
    gift = g.scalar_one_or_none()
    if gift is None:
        raise HTTPException(404, "gift not found")
    # ↓↓↓ 下面这段照你原来的扣款/写账逻辑挪进来；只把「user_id=」一律写成「me_u」
    rec = GiftRecord(
        stream_key=stream_key,
        gift_id=gift_id,
        count=count,
        user_id=me_u,
    )
    db.add(rec)
    await db.commit()
    return {"ok": True, "count": count, "user_id": me_u}


@router.get("/gift/rank")
async def get_rank(stream_key: str, limit:int=10, db: AsyncSession = Depends(get_db)):
    subq = select(
        GiftRecord.user_id,
        func.sum(GiftRecord.total_score).label("sum_score")
    ).where(GiftRecord.stream_key == stream_key).group_by(GiftRecord.user_id).subquery()
    q = select(subq).order_by(desc(subq.c.sum_score)).limit(limit)
    res = await db.execute(q)
    return {"data": res.all()}

# WebSocket实时礼物广播
@router.websocket("/live/gift_ws/{stream_key}")
async def gift_ws(websocket: WebSocket, stream_key: str):
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            await websocket.send_text(json.dumps({
                "type":"gift",
                "user_id":data["user_id"],
                "gift_name":data["gift_name"],
                "count":data["count"],
                "msg":f"用户{data['user_id']}送出{data['gift_name']} x{data['count']}"
            }))
    except WebSocketDisconnect:
        pass
