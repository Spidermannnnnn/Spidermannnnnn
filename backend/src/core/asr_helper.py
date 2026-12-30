import whisper
import asyncio
from typing import Optional

model = whisper.load_model("base")

async def run_asr(audio_path: str) -> str:
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, model.transcribe, audio_path)
    return result["text"]
