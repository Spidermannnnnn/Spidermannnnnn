from pydantic import BaseModel, ConfigDict, Field   # 🔒 #141
from datetime import datetime
from typing import List, Dict, Any

class CanvasCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=64)   # 🔒 #141 空标题当场 422
    content: str | None = None

class CanvasSavePayload(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=64)   # 🔒 #141 空标题当场 422
    nodes: List[Dict[str, Any]]
    edges: List[Dict[str, Any]]

class CanvasOut(BaseModel):
    id: int
    tenant_id: int
    user_id: int
    title: str = Field(min_length=1, max_length=64)   # 🔒 #141
    nodes: str | None = None
    edges: str | None = None
    created_at: datetime | str | None = None

    class Config:
        from_attributes = True
