from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List

class ScriptBase(BaseModel):
    title: str
    content: str
    scene_list: Optional[List] = None
    tenant_id: Optional[int] = None

class ScriptCreate(ScriptBase):
    pass

class ScriptSchema(ScriptBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
