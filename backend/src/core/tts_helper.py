import asyncio
import tempfile
from edge_tts import Communicate
from src.core.minio_client import minio_client
from src.core.settings import settings

async def generate_tts_audio(text: str, voice: str) -> str:
    """
    edge tts 生成mp3，上传minio，返回访问url
    """
    communicate = Communicate(text, voice)
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        tmp_path = tmp.name
    await communicate.save(tmp_path)
    obj_name = f"tts/{asyncio.get_event_loop().time()}.mp3"
    minio_client.fput_object(
        bucket_name=settings.MINIO_BUCKET,
        object_name=obj_name,
        file_path=tmp_path,
        content_type="audio/mpeg"
    )
    import os
    os.remove(tmp_path)
    return f"{settings.MINIO_ENDPOINT}/{settings.MINIO_BUCKET}/{obj_name}"
