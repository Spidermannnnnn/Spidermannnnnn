from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.db.database import AsyncSessionLocal
from src.models.role import Role
from src.core.rbac import require_permission
from pydantic import BaseModel

router = APIRouter()
async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess

class RoleCreateReq(BaseModel):
    name: str
    tenant_id: int | None = None
    permissions: list[str]

@router.post("/role/create")
async def create_role(
    req: RoleCreateReq,
    db: AsyncSession = Depends(get_db),
    _ = Depends(require_permission("rbac:create"))
):
    r = Role(name=req.name, tenant_id=req.tenant_id, permissions=req.permissions, is_global=req.tenant_id is None)
    db.add(r)
    await db.commit()
    await db.refresh(r)
    return r

@router.get("/role/list")
async def list_role(
    tenant_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    _ = Depends(require_permission("rbac:list"))
):
    q = select(Role)
    if tenant_id:
        q = q.where(Role.tenant_id == tenant_id)
    res = await db.execute(q)
    return {"data": res.scalars().all()}
