from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List


# Material
class MaterialCreate(BaseModel):
    name: str
    type: str


class MaterialOut(MaterialCreate):
    id: int
    tenant_id: int
    bucket: str
    object_name: str
    created_by: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True


# Script
class ScriptCreate(BaseModel):
    title: str
    content: Optional[str] = None


class ScriptUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None


class ScriptOut(ScriptCreate):
    id: int
    tenant_id: int
    created_by: Optional[int]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Render Job
class RenderSubmit(BaseModel):
    script_id: Optional[int] = None


class RenderOut(BaseModel):
    id: int
    tenant_id: int
    script_id: Optional[int]
    status: str
    progress: float
    task_id: Optional[str]
    output_bucket: Optional[str]
    output_object: Optional[str]
    error_msg: Optional[str]
    created_at: datetime
    finished_at: Optional[datetime]

    class Config:
        from_attributes = True
