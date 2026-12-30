from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class AsrTaskBase(BaseModel):
    task_id: str
    status: str
    user_id: int
    audio_url: Optional[str] = None
    result_text: Optional[str] = None
    tenant_id: Optional[int] = None

class AsrTaskCreate(AsrTaskBase):
    pass

class AsrTaskSchema(AsrTaskBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
