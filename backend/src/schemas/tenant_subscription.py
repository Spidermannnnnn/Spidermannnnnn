from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class TenantSubscriptionBase(BaseModel):
    tenant_id: int
    plan_id: int
    start_at: datetime
    end_at: datetime
    status: str = "active"

class TenantSubscriptionCreate(TenantSubscriptionBase):
    pass

class TenantSubscriptionOut(TenantSubscriptionBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True
