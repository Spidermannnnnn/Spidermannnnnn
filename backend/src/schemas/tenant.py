from pydantic import BaseModel
from typing import Optional

class TenantCreate(BaseModel):
    name: str
    contact: Optional[str] = None

class TenantUpdate(BaseModel):
    name: Optional[str] = None
    contact: Optional[str] = None
    status: Optional[int] = None

class TenantRecharge(BaseModel):
    amount: int

class TenantOut(BaseModel):
    id: int
    name: str
    contact: Optional[str] = None
    balance: int
    status: int
    created_at: Optional[str] = None

    class Config:
        from_attributes = True
