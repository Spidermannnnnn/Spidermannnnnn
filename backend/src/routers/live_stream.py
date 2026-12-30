from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.db.database import AsyncSessionLocal
from src.models.canvas import Canvas
from src.core.rbac import require_permission
import json
import subprocess

router = APIRouter()
async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess

# 启动FFmpeg循环推流画布成片到RTMP
@router.post("/live/start")
async def start_live(
    canvas_id: int,
    stream_key: str,
    tenant_id: int,
    db: AsyncSession = Depends(get_db),
    _ = Depends(require_permission("live:start"))
):
    res = await db.execute(select(Canvas).where(Canvas.id == canvas_id, Canvas.tenant_id == tenant_id))
    canvas = res.scalar_one_or_none()
    if not canvas:
        return {"err": "画布不存在"}
    rtmp_url = f"rtmp://127.0.0.1:1935/live/{stream_key}"
    # 循环推流，适合短剧轮播
    cmd = [
        "ffmpeg", "-re", "-stream_loop", "-1",
        "-i", canvas.output_video_url,
        "-c:v", "libx264", "-c:a", "aac",
        "-f", "flv", rtmp_url
    ]
    subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return {"rtmp_url": rtmp_url, "msg": "直播已启动"}

# WebSocket弹幕实时通道
@router.websocket("/live/danmaku/{stream_key}")
async def danmaku_ws(websocket: WebSocket, stream_key: str):
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            # 这里可以写库、广播给所有在线观众
            await websocket.send_text(json.dumps({"type":"danmaku","content":data["content"]}))
    except WebSocketDisconnect:
        pass
