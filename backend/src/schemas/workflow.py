from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime


class CanvasNode(BaseModel):
    id: str
    type: str
    position: Dict[str, float]
    data: Dict[str, Any]


class CanvasEdge(BaseModel):
    id: str
    source: str
    target: str
    sourceHandle: Optional[str] = None
    targetHandle: Optional[str] = None


class CanvasCreate(BaseModel):
    name: str
    project_id: str
    nodes: List[CanvasNode] = []
    edges: List[CanvasEdge] = []
    config: Dict[str, Any] = {}


class CanvasOut(CanvasCreate):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class WorkflowSubmit(BaseModel):
    canvas_id: int


class TaskOut(BaseModel):
    id: int
    canvas_id: int
    status: str
    node_states: Dict[str, str]
    node_outputs: Dict[str, Any]
    error_msg: Optional[str]
    created_at: datetime
    finished_at: Optional[datetime]

    class Config:
        from_attributes = True


class AssetCreate(BaseModel):
    project_id: str
    name: str
    asset_type: str
    url: str
    meta: Dict[str, Any] = {}


class AssetOut(AssetCreate):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True
