from pydantic import BaseModel
from datetime import datetime

class WalletOut(BaseModel):
    id: int
    tenant_id: int
    user_id: int
    balance: float
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class WalletAdjust(BaseModel):
    amount: float
    remark: str | None = None
