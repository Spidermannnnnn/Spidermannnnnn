from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.db.database import AsyncSessionLocal
from src.models.live_interactive import LiveInteractiveNode
from src.routers.branch import match_rule
from src.ws_stat_push import push_stat
import json

router = APIRouter()


async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess


@router.websocket("/live/danmaku/branch/{stream_key}")
async def danmaku_branch_ws(
    websocket: WebSocket,
    stream_key: str,
    canvas_id: int = Query(...),
    stream_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    直播间弹幕通道：
    - 普通弹幕原样广播；
    - 命中互动分支规则时，返回 branch_switch 事件，携带目标镜头节点ID。
    """
    await websocket.accept()

    # 加载该画布（及直播间）的分支规则
    stmt = select(LiveInteractiveNode).where(LiveInteractiveNode.canvas_id == canvas_id)
    if stream_id is not None:
        stmt = stmt.where(LiveInteractiveNode.stream_id == stream_id)
    res = await db.execute(stmt)
    rules = res.scalars().all()

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            content = data.get("content", "")

            hit = match_rule(content, rules)
            if hit:
                await websocket.send_text(json.dumps({
                    "type": "branch_switch",
                    "rule_id": hit.id,
                    "label": hit.label,
                    "source_node_id": hit.source_node_id,
                    "target_node_id": hit.target_node_id,
                    "keywords": hit.keywords,
                    "msg": "命中互动分支，切换镜头",
                }, ensure_ascii=False))
                # 分支命中会改变统计口径：投一个总线事件，所有实例上有观众的一侧各自刷新推送
                if stream_id is not None:
                    try:
                        await push_stat(stream_id, reason="branch_hit")
                    except Exception:  # noqa: BLE001 —— 统计刷新失败不能影响弹幕/切镜
                        pass
            else:
                await websocket.send_text(json.dumps({
                    "type": "danmaku",
                    "content": content,
                }, ensure_ascii=False))
    except WebSocketDisconnect:
        pass
