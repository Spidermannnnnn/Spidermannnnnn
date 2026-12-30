from pydantic import BaseModel
from datetime import datetime
from typing import List, Dict, Any, Optional

class SnapshotCreate(BaseModel):
    canvas_id: int
    title: str

class SnapshotOut(BaseModel):
    id: int
    canvas_id: int
    title: str
    nodes: Optional[str]
    edges: Optional[str]
    created_at: datetime
    class Config:
        from_attributes = True

class ShareCreate(BaseModel):
    canvas_id: int
    password: Optional[str] = None
    readonly: bool = True
    expire_hours: Optional[int] = None

class ShareOut(BaseModel):
    id: int
    canvas_id: int
    share_code: str
    password: Optional[str]
    readonly: bool
    expire_at: Optional[datetime]
    created_at: datetime
    class Config:
        from_attributes = True

class RenderSubmitPayload(BaseModel):
    canvas_id: int
    title: str
