from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from src.core.billing import tenant_of
from src.db.database import AsyncSessionLocal
from src.models.redeem_code import RedeemCode
from src.models.subscription import UserSubscription, BillingRecord
from src.core.auth import get_current_user
from datetime import datetime
import uuid

router = APIRouter(prefix="/api/v1/redeem", tags=["兑换码"])

class RedeemCreate(BaseModel):
    add_render_minutes: float
    add_cloud_seconds: float = 0
    add_storage_gb: float
    expire_at: datetime | None = None

class RedeemUse(BaseModel):
    code: str

@router.post("/admin/generate")
async def generate_code(payload: RedeemCreate, user=Depends(get_current_user)):
    # 简易管理员判断，后续可改成独立权限中间件
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="仅管理员可生成兑换码")
    code_str = uuid.uuid4().hex.upper()
    async with AsyncSessionLocal() as sess:
        rc = RedeemCode(
            code=code_str,
            add_render_minutes=payload.add_render_minutes,
            add_cloud_seconds=payload.add_cloud_seconds,
            add_storage_gb=payload.add_storage_gb,
            expire_at=payload.expire_at
        )
        sess.add(rc)
        await sess.commit()
    return {"code": code_str, "add_render_minutes": payload.add_render_minutes,
            "add_cloud_seconds": payload.add_cloud_seconds, "add_storage_gb": payload.add_storage_gb}

@router.post("/use")
async def use_code(payload: RedeemUse, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    now = datetime.utcnow()
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(RedeemCode).where(RedeemCode.code == payload.code.upper()))
        rc = res.scalar_one_or_none()
        if not rc:
            raise HTTPException(status_code=404, detail="兑换码不存在")
        if rc.is_used:
            raise HTTPException(status_code=400, detail="兑换码已被使用")
        if rc.expire_at and rc.expire_at < now:
            raise HTTPException(status_code=400, detail="兑换码已过期")

        # 查找租户订阅，没有则新建空订阅
        sub_res = await sess.execute(select(UserSubscription).where(UserSubscription.tenant_id == tenant_id).order_by(UserSubscription.id.desc()))
        sub = sub_res.scalars().first()
        if not sub:
            sub = UserSubscription(
                tenant_id=tenant_id,
                plan_id=None,
                remaining_render_minutes=0.0,
                remaining_cloud_seconds=0.0,
                remaining_storage_gb=0.0
            )
            sess.add(sub)
            await sess.commit()
            await sess.refresh(sub)

        # 增加额度
        sub.remaining_render_minutes += rc.add_render_minutes
        sub.remaining_cloud_seconds = float(sub.remaining_cloud_seconds or 0) + float(rc.add_cloud_seconds or 0)
        sub.remaining_storage_gb += rc.add_storage_gb

        # 标记兑换码已使用
        rc.is_used = True
        rc.used_by_tenant_id = tenant_id
        rc.used_at = now

        # 写入充值流水
        bill = BillingRecord(
            tenant_id=tenant_id,
            consume_type="recharge",
            consume_minutes=rc.add_render_minutes,
            consume_gb=rc.add_storage_gb,
            remark=f"兑换码充值：{rc.code}"
        )
        sess.add(bill)
        await sess.commit()
    return {
        "msg": "兑换成功",
        "add_render_minutes": rc.add_render_minutes,
        "add_cloud_seconds": float(rc.add_cloud_seconds or 0),
        "add_storage_gb": rc.add_storage_gb
    }

@router.get("/admin/list")
async def list_code(user=Depends(get_current_user)):
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="仅管理员查看")
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(RedeemCode).order_by(RedeemCode.id.desc()))
        return res.scalars().all()


@router.delete("/admin/{code_id}")
async def delete_code(code_id: int, user=Depends(get_current_user)):
    """后台删除兑换码。已使用的码删除后不回滚已发放额度。"""
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="仅管理员可删除兑换码")
    async with AsyncSessionLocal() as sess:
        rc = await sess.get(RedeemCode, code_id)
        if not rc:
            raise HTTPException(status_code=404, detail="兑换码不存在")
        await sess.delete(rc)
        await sess.commit()
    return {"ok": True, "id": code_id}
