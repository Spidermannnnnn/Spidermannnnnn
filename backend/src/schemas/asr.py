from pydantic import BaseModel
from typing import Optional

class ASRTaskCreate(BaseModel):
    audio_url: Optional[str] = None
    status: Optional[str] = "pending"

class ASRTaskUpdate(BaseModel):
    audio_url: Optional[str] = None
    text_result: Optional[str] = None
    status: Optional[str] = None

class ASRTaskOut(BaseModel):
    id: int
    user_id: int
    audio_url: Optional[str] = None
    text_result: Optional[str] = None
    status: str

    class Config:
        from_attributes = True
