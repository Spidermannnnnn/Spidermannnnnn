from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class AvatarBase(BaseModel):
    name: str
    avatar_url: str
    voice_id: Optional[str] = None
    tenant_id: Optional[int] = None

class AvatarCreate(AvatarBase):
    pass

class AvatarSchema(AvatarBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
