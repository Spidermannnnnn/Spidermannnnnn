from pydantic import BaseModel
from datetime import datetime

class MaterialBase(BaseModel):
    name: str
    category: str = "other"

class MaterialCreate(MaterialBase):
    pass

class MaterialOut(MaterialBase):
    id: int
    file_key: str
    file_url: str
    file_size: int
    file_type: str | None
    is_deleted: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
