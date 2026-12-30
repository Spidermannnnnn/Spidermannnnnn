from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.tenant import Tenant

router = APIRouter(prefix="/api/v1/tenant", tags=["租户管理"])


class TenantSave(BaseModel):
    id: int | None = None
    name: str
    contact_email: str | None = None
    is_active: bool = True


@router.get("/list")
async def list_tenant(user=Depends(get_current_user)):
    if not getattr(user, "is_admin", False):
        raise HTTPException(status_code=403, detail="仅管理员可查看租户")
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Tenant).order_by(Tenant.id.desc()))
        return res.scalars().all()


@router.post("/save")
async def save_tenant(payload: TenantSave, user=Depends(get_current_user)):
    if not getattr(user, "is_admin", False):
        raise HTTPException(status_code=403, detail="仅管理员可维护租户")
    async with AsyncSessionLocal() as sess:
        if payload.id:
            tenant = await sess.scalar(select(Tenant).where(Tenant.id == payload.id))
            if not tenant:
                raise HTTPException(status_code=404, detail="租户不存在")
        else:
            tenant = Tenant()
            sess.add(tenant)
        tenant.name = payload.name
        tenant.contact_email = payload.contact_email
        tenant.is_active = payload.is_active
        await sess.commit()
        await sess.refresh(tenant)
        return {"id": tenant.id}


@router.delete("/{tenant_id}")
async def delete_tenant(tenant_id: int, user=Depends(get_current_user)):
    if not getattr(user, "is_admin", False):
        raise HTTPException(status_code=403, detail="仅管理员可删除租户")
    async with AsyncSessionLocal() as sess:
        tenant = await sess.scalar(select(Tenant).where(Tenant.id == tenant_id))
        if not tenant:
            raise HTTPException(status_code=404, detail="租户不存在")
        await sess.delete(tenant)
        try:
            await sess.commit()
        except IntegrityError:
            await sess.rollback()
            raise HTTPException(status_code=400, detail="该租户下仍有关联数据，无法删除")
        return {"ok": True}
