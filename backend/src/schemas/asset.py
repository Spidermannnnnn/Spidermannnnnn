from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class AssetSchema(BaseModel):
    id: int
    tenant_id: int
    name: str
    asset_type: str
    url: str
    bucket: str
    file_key: str
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True
