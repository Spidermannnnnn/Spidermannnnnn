from pydantic import BaseModel
from enum import Enum

class RenderEngine(str, Enum):
    MUSETALK = "musetalk"
    SADTALKER = "sadtalker"

class RenderTaskReq(BaseModel):
    avatar_url: str
    audio_url: str
    engine: RenderEngine = RenderEngine.MUSETALK
    fps: int = 25
    resolution: str = "720p"
