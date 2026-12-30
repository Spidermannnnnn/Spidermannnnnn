from pydantic import BaseModel
from datetime import datetime
class BillCreate(BaseModel):
    tenant_id: int
    user_id: int
    type: str
    amount: float
    remark: str | None = None

class BillOut(BillCreate):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True
