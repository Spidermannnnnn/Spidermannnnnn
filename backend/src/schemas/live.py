from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class LiveBase(BaseModel):
    title: str
    stream_key: str
    rtmp_url: str
    status: str
    avatar_id: Optional[int] = None
    script_id: Optional[int] = None
    tenant_id: Optional[int] = None

class LiveCreate(LiveBase):
    pass

class LiveSchema(LiveBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
