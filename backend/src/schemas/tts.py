from pydantic import BaseModel
from datetime import datetime

class TTSGenerate(BaseModel):
    text: str
    voice: str = "zh-CN-YunyangNeural"

class TTSOut(BaseModel):
    url: str
    text: str
    voice: str
    created_at: datetime

    class Config:
        from_attributes = True
