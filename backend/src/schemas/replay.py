from pydantic import BaseModel
from typing import Optional

class ReplayCreate(BaseModel):
    title: str
    live_id: Optional[int] = None
    video_url: Optional[str] = None

class ReplayOut(BaseModel):
    id: int
    title: str
    live_id: Optional[int] = None
    user_id: int
    video_url: Optional[str] = None
    created_at: Optional[str] = None

    class Config:
        from_attributes = True
