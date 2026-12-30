from fastapi import APIRouter, Depends, HTTPException
from src.db.database import AsyncSessionLocal
from sqlalchemy import select
from src.models.stream import StreamRoom
from src.core.auth import get_current_user
import uuid
from pydantic import BaseModel
from datetime import datetime
import httpx

router = APIRouter(prefix="/api/v1/stream", tags=["直播流管理"])

MEDIAMTX_API = "http://127.0.0.1:9997"

class StreamOut(BaseModel):
    id: int
    stream_id: str
    title: str
    is_recording: bool
    record_path: str
    created_at: datetime
    class Config:
        from_attributes = True

@router.post("/create", response_model=StreamOut)
async def create_stream(title: str = "AI短剧直播", user=Depends(get_current_user)):
    stream_id = f"live_{uuid.uuid4().hex[:12]}"
    async with AsyncSessionLocal() as sess:
        room = StreamRoom(stream_id=stream_id, title=title)
        sess.add(room)
        await sess.commit()
        await sess.refresh(room)
    return room

@router.get("/{stream_id}", response_model=StreamOut)
async def get_stream_info(stream_id: str, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(StreamRoom).where(StreamRoom.stream_id == stream_id))
        room = res.scalar_one_or_none()
        if not room:
            raise HTTPException(status_code=404, detail="直播间不存在")
        return room

@router.post("/{stream_id}/record/start")
async def start_record(stream_id: str, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(StreamRoom).where(StreamRoom.stream_id == stream_id))
        room = res.scalar_one_or_none()
        if not room:
            raise HTTPException(status_code=404, detail="直播间不存在")
        if room.is_recording:
            return {"msg": "已经在录制中"}
    # 调用mediamtx api开启录制
    async with httpx.AsyncClient() as client:
        r = await client.post(f"{MEDIAMTX_API}/v1/config/global", json={
            "runOnReady": f"ffmpeg -i rtsp://127.0.0.1:8554/{stream_id} -c copy -f mp4 /record/{stream_id}.mp4"
        })
    async with AsyncSessionLocal() as sess:
        room.is_recording = True
        room.record_path = f"/record/{stream_id}.mp4"
        await sess.commit()
    return {"msg": "录制已开启", "record_path": room.record_path}

@router.post("/{stream_id}/record/stop")
async def stop_record(stream_id: str, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(StreamRoom).where(StreamRoom.stream_id == stream_id))
        room = res.scalar_one_or_none()
        if not room:
            raise HTTPException(status_code=404, detail="直播间不存在")
        room.is_recording = False
        await sess.commit()
    return {"msg": "录制停止"}

@router.get("/{stream_id}/urls")
async def get_stream_urls(stream_id: str, user=Depends(get_current_user)):
    return {
        "rtsp_publish": f"rtsp://127.0.0.1:8554/{stream_id}",
        "webrtc_play": f"http://127.0.0.1:8889/{stream_id}",
        "hls_play": f"http://127.0.0.1:8888/{stream_id}/index.m3u8"
    }
