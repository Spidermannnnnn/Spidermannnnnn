from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
import aiohttp
import json
from src.core.rbac import require_permission

router = APIRouter()
LIVEPORTRAIT_URL = "http://127.0.0.1:9870/infer"

@router.websocket("/avatar/rtc")
async def avatar_rtc(websocket: WebSocket, avatar_id: str):
    await websocket.accept()
    async with aiohttp.ClientSession() as session:
        try:
            while True:
                raw = await websocket.receive_text()
                payload = json.loads(raw)
                # 前端传音频帧/表情参数，推给LivePortrait
                req_data = {"avatar_id":avatar_id,"audio":payload["audio"]}
                async with session.post(LIVEPORTRAIT_URL, json=req_data) as resp:
                    res = await resp.json()
                # 返回数字人图像帧给前端WebRTC
                await websocket.send_text(json.dumps({"frame":res["frame"],"expr":res["expression"]}))
        except WebSocketDisconnect:
            pass
