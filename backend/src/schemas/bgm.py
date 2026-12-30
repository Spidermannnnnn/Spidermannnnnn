from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class BgmBase(BaseModel):
    name: str
    url: str
    duration: Optional[float] = None
    artist: Optional[str] = None
    tenant_id: Optional[int] = None

class BgmCreate(BgmBase):
    pass

class BgmSchema(BgmBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
