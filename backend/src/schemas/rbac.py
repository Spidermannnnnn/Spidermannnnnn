from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional


class TenantCreate(BaseModel):
    name: str
    slug: str


class TenantOut(TenantCreate):
    id: int
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class PermissionCreate(BaseModel):
    code: str
    name: str
    description: Optional[str] = None


class PermissionOut(PermissionCreate):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class RoleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    permission_ids: List[int] = []
    tenant_id: Optional[int] = None


class RoleOut(BaseModel):
    id: int
    tenant_id: Optional[int]
    name: str
    description: Optional[str]
    permissions: List[PermissionOut]
    created_at: datetime

    class Config:
        from_attributes = True


class UserRoleAssign(BaseModel):
    user_id: int
    role_ids: List[int]
