"""直播间实时统计 WebSocket（跨进程/跨实例广播）

原来的问题：``active_connections`` 是进程内字典，``push_stat`` 只把消息发给
**本进程**里的连接。4 worker 的实例里，一半观众的统计永远不更新；多实例部署后
只有接到触发请求的那个实例上的观众能收到。触发点（分支命中）和订阅者根本不在一个进程。

改造后的切分：
- 连接注册表 ``active_connections`` 仍然留在进程内（这是对的，WebSocket 不能跨进程搬）；
- ``push_stat(stream_id)`` 不再查库、不再 send，只往总线投一个 ``stat`` 事件；
- 每个进程订阅 ``bus:stat``，收到事件后**只在自己有订阅者时**才查库并推送。

代价：N 个实例 = 最多 N 次聚合查询/次触发（每个实例只在自己有观众时才查），
换来的是「谁触发都能让所有观众收到」。要用 Pub/Sub 传统计结果也可以，
但那要把结果序列化进消息体（体积大且各实例的查询口径可能不同），没必要。
"""
import json
from typing import Dict, Set

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import func, select

from src.core.bus import bus
from src.db.database import AsyncSessionLocal
from src.models.live_branch_log import LiveBranchLog

# 直播间订阅集合：stream_id -> 一组 ws 连接（仅本进程）
active_connections: Dict[int, Set[WebSocket]] = {}

CH_STAT = "stat"


async def _build_payload(stream_id: int) -> str:
    async with AsyncSessionLocal() as session:
        # 分支统计
        branch_sql = (
            select(
                LiveBranchLog.source_node_id,
                LiveBranchLog.target_node_id,
                func.count(LiveBranchLog.id).label("cnt"),
            )
            .where(LiveBranchLog.stream_id == stream_id)
            .group_by(LiveBranchLog.source_node_id, LiveBranchLog.target_node_id)
            .order_by(func.count(LiveBranchLog.id).desc())
        )
        branch_rows = (await session.execute(branch_sql)).all()
        branch_top = [{"source": x[0], "target": x[1], "count": x[2]} for x in branch_rows]

        # 关键词热度
        kw_sql = (
            select(LiveBranchLog.keyword_hit, func.count(LiveBranchLog.id).label("cnt"))
            .where(LiveBranchLog.stream_id == stream_id)
            .group_by(LiveBranchLog.keyword_hit)
            .order_by(func.count(LiveBranchLog.id).desc())
        )
        kw_rows = (await session.execute(kw_sql)).all()
        kw_top = [{"word": x[0], "count": x[1]} for x in kw_rows]

    return json.dumps(
        {"type": "stat_update", "data": {"branch_top": branch_top, "keyword_top": kw_top}},
        ensure_ascii=False,
        default=str,
    )


async def push_stat(stream_id: int, reason: str = "") -> None:
    """触发一次统计刷新：只投总线事件，谁有观众谁自己去查库推送。"""
    await bus.publish(CH_STAT, {"stream_id": int(stream_id), "reason": reason})


async def _push_local(stream_id: int) -> None:
    conns = list(active_connections.get(stream_id) or ())
    if not conns:
        return
    payload = await _build_payload(stream_id)
    dead = []
    for ws in conns:
        try:
            await ws.send_text(payload)
        except Exception:  # noqa: BLE001
            dead.append(ws)
    for ws in dead:
        active_connections.get(stream_id, set()).discard(ws)


async def _on_bus_stat(payload: dict) -> None:
    stream_id = int(payload.get("stream_id") or 0)
    if not stream_id:
        return
    await _push_local(stream_id)


bus.on(CH_STAT, _on_bus_stat)


async def stat_ws_endpoint(ws: WebSocket, stream_id: int):
    await ws.accept()
    active_connections.setdefault(stream_id, set()).add(ws)
    try:
        # 连上立刻推一次当前统计（本地直推，不必绕总线）
        await _push_local(stream_id)
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        s = active_connections.get(stream_id)
        if s:
            s.discard(ws)
            if not s:
                active_connections.pop(stream_id, None)
