from pydantic import BaseModel
from typing import List, Dict, Any
class RenderTaskCreate(BaseModel):
    canvas_data: List[Dict[str, Any]]
    edges: List[Dict[str, Any]]
    name: str
