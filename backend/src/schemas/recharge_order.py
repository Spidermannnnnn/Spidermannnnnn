from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class RechargeOrderBase(BaseModel):
    tenant_id: int
    user_id: int
    plan_id: Optional[int] = None
    amount: float
    pay_method: Optional[str] = None
    status: str = "pending"

class RechargeOrderCreate(RechargeOrderBase):
    order_no: str

class RechargeOrderOut(RechargeOrderBase):
    id: int
    order_no: str
    pay_time: Optional[datetime] = None
    created_at: datetime
    class Config:
        from_attributes = True
