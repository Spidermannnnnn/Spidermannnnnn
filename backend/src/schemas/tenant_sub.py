from pydantic import BaseModel, ConfigDict
from datetime import datetime


class TenantSubCreate(BaseModel):
    tenant_id: int
    plan_id: int
    start_at: datetime
    end_at: datetime


class TenantSubOut(TenantSubCreate):
    id: int
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
