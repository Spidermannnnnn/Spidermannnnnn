import edge_tts
import uuid
import os
from src.config import settings

async def text2audio(text: str, voice_id: str = "zh-CN-XiaoxiaoNeural") -> str:
    """生成音频并上传minio，返回访问url"""
    file_name = f"tts/{uuid.uuid4().hex}.mp3"
    local_path = f"./tmp/{file_name}"
    os.makedirs("./tmp/tts", exist_ok=True)

    communicate = edge_tts.Communicate(text, voice_id)
    await communicate.save(local_path)

    from src.utils.minio_client import minio_upload
    await minio_upload(local_path, settings.MINIO_BUCKET_ASSETS, file_name)

    os.remove(local_path)
    return f"http://{settings.MINIO_ENDPOINT}/{settings.MINIO_BUCKET_ASSETS}/{file_name}"

if __name__ == "__main__":
    import asyncio
    url = asyncio.run(text2audio("女主缓缓睁开双眼，四周一片陌生，她不知道自己身在何处。"))
    print("✅ 音频地址：", url)
