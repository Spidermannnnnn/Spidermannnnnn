import whisper
import os
import uuid
from src.config import settings
from src.utils.minio_client import minio_upload, get_public_url
import logging

logger = logging.getLogger(__name__)
model = None

def load_whisper_model(model_size: str = "base"):
    global model
    if model is None:
        model = whisper.load_model(model_size)
    return model

async def audio2text(audio_url: str = None, local_audio_path: str = None):
    """
    ASR 语音转文字
    :param audio_url: minio音频地址
    :param local_audio_path: 本地音频文件
    :return: 识别文本、分段信息
    """
    model = load_whisper_model("base")
    tmp_path = f"./tmp/asr/{uuid.uuid4().hex}.mp3"
    os.makedirs("./tmp/asr", exist_ok=True)

    if audio_url:
        import requests
        resp = requests.get(audio_url)
        with open(tmp_path, "wb") as f:
            f.write(resp.content)
    elif local_audio_path:
        import shutil
        shutil.copy(local_audio_path, tmp_path)
    else:
        raise ValueError("需要 audio_url 或者 local_audio_path")

    result = model.transcribe(tmp_path, language="zh")
    os.remove(tmp_path)
    return {
        "text": result["text"],
        "segments": result["segments"]
    }

if __name__ == "__main__":
    import asyncio
    # 测试：填入你刚才TTS生成的音频链接
    res = asyncio.run(audio2text(audio_url="http://127.0.0.1:9002/material/tts/72182d804b1547279fb6111034f8a0e9.mp3"))
    print("ASR识别结果：", res)
