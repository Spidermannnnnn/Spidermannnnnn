"""TTS 配音：火山引擎（线上）/ edge-tts（本地兜底）二选一，产物落 MinIO。

原实现两个硬问题：
1. ``TtsService.synthesis`` 是**同步阻塞**调用，直接放在 async 路由里会把整个事件循环卡住
   ——一个 TTS 请求能让同进程所有请求排队（1 亿 DAU 主线里这是绝对不能留的）；
2. 桶没建就直接 put_object，第一次调用必 500。

现在：火山凭证齐全走火山（线程池执行），否则自动降级到 edge-tts（本机已装、可离线跑通），
两者产物都是 mp3，前端拿到 audio_url 即可播放。
"""
from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import os
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from src.config import settings
from src.core.auth import get_current_user
from src.core.storage import make_minio_client, save_local_file

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tts", tags=["TTS配音｜音频生成预览"])

VOICES = [
    {"voice_id": "zh_female_shuangkuaisisi_moon_bigtts", "name": "爽快思思（女·通用）"},
    {"voice_id": "zh_male_ahu_conversation_wvae_bigtts", "name": "阿虎（男·对话）"},
    {"voice_id": "zh_female_wanwanxiaohe_moon_bigtts", "name": "湾湾小何（女·温柔）"},
    {"voice_id": "zh_male_liufei_moon_bigtts", "name": "刘飞（男·沉稳）"},
    {"voice_id": "zh_female_xnxdd_bigtts", "name": "小暖（女·甜宠）"},
]


class TTSGenReq(BaseModel):
    text: str
    voice_id: str = "zh_female_shuangkuaisisi_moon_bigtts"
    speed: float = 1.0


minio_client = make_minio_client()


def _ensure_bucket() -> None:
    b = settings.MINIO_BUCKET_AUDIO
    if not minio_client.bucket_exists(b):
        minio_client.make_bucket(b)


def _public_url(obj: str) -> str:
    base = (settings.MINIO_PUBLIC_BASE or "").rstrip("/")
    if base.startswith("http"):
        return f"{base}/{settings.MINIO_BUCKET_AUDIO}/{obj}"
    return f"{base}/{settings.MINIO_BUCKET_AUDIO}/{obj}"


def _volc_ready() -> bool:
    return bool(settings.VOLC_ACCESS_KEY and settings.VOLC_SECRET_KEY and settings.VOLC_APPID)


def _volc_synth(text: str, voice_id: str, speed: float) -> bytes:
    from volcengine.tts import TtsService

    tts = TtsService(settings.VOLC_ACCESS_KEY, settings.VOLC_SECRET_KEY)
    return tts.synthesis(
        appid=settings.VOLC_APPID,
        text=text,
        voice_type=voice_id,
        speed=speed,
        cluster=settings.VOLC_CLUSTER,
        audio_format="mp3",
    )


def _edge_reachable(timeout: float = 2.0) -> bool:
    """edge-tts 要连微软的语音服务；网络受限时它自己的连接没有超时，会挂好几分钟。

    先做一次 2 秒 TCP 探测，不通就直接 502，别把请求挂死（也不能靠
    asyncio.wait_for：edge-tts 内部收尾不响应取消，超时也炸不掉）。
    """
    import socket

    try:
        with socket.create_connection(("speech.platform.bing.com", 443), timeout=timeout):
            return True
    except OSError:
        return False


async def _edge_synth(text: str, voice_id: str) -> bytes:
    """本地兜底：edge-tts（免费、无需密钥），**放在子进程里跑**。

    为什么不用 wait_for 直接取消协程：edge-tts 内部是 aiohttp websocket，网络不通时
    连接挂起且不响应 CancelledError，`asyncio.wait_for` 到点也返回不了（实测挂 90 秒+）。
    子进程的做法可以在超时后直接 kill，接口一定能按时返回 502。
    """
    import sys

    edge_voice = voice_id if "Neural" in voice_id else ""
    fd, path = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    code = (
        "import sys\n"
        "sys.path.insert(0, r'" + str(Path(__file__).resolve().parents[2]) + "')\n"
        "from src.infer.edge_tts import tts_generate_sync\n"
        "tts_generate_sync(sys.argv[1], voice=(sys.argv[2] or None), out_path=sys.argv[3])\n"
    )
    timeout = float(getattr(settings, "TTS_TIMEOUT_SECONDS", 20))
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-c", code, text, edge_voice, path,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(proc.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(Exception):
                proc.kill()
            with contextlib.suppress(Exception):
                await proc.wait()
            raise TimeoutError(f"edge-tts 合成超过 {timeout:.0f} 秒（网络受限）")
        if proc.returncode != 0:
            raise RuntimeError(f"edge-tts 子进程退出码 {proc.returncode}")
        with open(path, "rb") as f:
            return f.read()
    finally:
        with contextlib.suppress(OSError):
            os.remove(path)


@router.get("/voices")
async def list_voices():
    if _volc_ready():
        return {"items": VOICES, "engine": "volcengine"}
    from src.infer.edge_tts import edge_voice_list

    return {"items": edge_voice_list(), "engine": "edge-tts"}


@router.post("/generate")
async def tts_generate_api(req: TTSGenReq, user=Depends(get_current_user)):
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(400, "text 不能为空")
    if len(text) > 3000:
        raise HTTPException(400, "单次合成文本不能超过 3000 字")

    try:
        if _volc_ready():
            audio = await run_in_threadpool(_volc_synth, text, req.voice_id, req.speed)
        else:
            try:
                # DNS 解析本身没有超时（受限网络下 getaddrinfo 能挂几分钟），
                # 所以连探测一起套 wait_for，最多 4 秒判死。
                reachable = await asyncio.wait_for(asyncio.to_thread(_edge_reachable, 2.0),
                                                  timeout=4.0)
            except asyncio.TimeoutError:
                reachable = False
            if not reachable:
                raise HTTPException(502, "TTS 合成失败：edge-tts 服务不可达（网络受限）")
            audio = await _edge_synth(text, req.voice_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("TTS 合成失败: %s", e)
        raise HTTPException(502, f"TTS 合成失败：{e}") from e

    if not audio:
        raise HTTPException(502, "TTS 返回空音频")

    # 产物必须走统一存储层：直接 put_object 在 MinIO 半死时会卡住请求（且不回落本地）。
    fd, tmp_path = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        with open(tmp_path, "wb") as f:
            f.write(audio)
        saved = await run_in_threadpool(save_local_file, tmp_path, "tts", "audio/mpeg")
    finally:
        with contextlib.suppress(OSError):
            os.remove(tmp_path)
    return {"audio_url": saved["url"], "engine": "volcengine" if _volc_ready() else "edge-tts",
            "size": len(audio)}
