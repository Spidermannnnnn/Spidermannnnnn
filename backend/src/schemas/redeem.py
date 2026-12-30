from pydantic import BaseModel
from datetime import datetime
class RedeemCreate(BaseModel):
    plan_id: int
    quota: int
    expired_at: datetime | None = None

class RedeemOut(RedeemCreate):
    id: int
    code: str
    used: int
    is_active: bool
    created_at: datetime
    class Config:
        from_attributes = True
