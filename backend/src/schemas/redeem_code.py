from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class RedeemCodeBase(BaseModel):
    code: str
    plan_id: int
    quota: int = 1
    expired_at: Optional[datetime] = None
    is_active: bool = True

class RedeemCodeCreate(RedeemCodeBase):
    pass

class RedeemCodeOut(RedeemCodeBase):
    id: int
    used: int
    used_by_tenant_id: Optional[int] = None
    used_at: Optional[datetime] = None
    created_at: datetime
    class Config:
        from_attributes = True
