from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from src.db.database import AsyncSessionLocal
from src.models.cps import CpsPromoter, CpsLink, CpsOrderRecord, CpsWithdraw
from src.core.rbac import require_permission
import uuid
from decimal import Decimal
from pydantic import BaseModel

router = APIRouter()
async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess

class PromoterCreateReq(BaseModel):
    tenant_id: int
    user_id: int
    rate: float

class LinkCreateReq(BaseModel):
    promoter_id: int
    target_script_id: int | None = None

# 创建推广人
@router.post("/cps/promoter")
async def create_promoter(req: PromoterCreateReq, db: AsyncSession = Depends(get_db), _ = Depends(require_permission("cps:create"))):
    p = CpsPromoter(tenant_id=req.tenant_id, user_id=req.user_id, rate=req.rate)
    db.add(p)
    await db.commit()
    await db.refresh(p)
    # 直接返回 ORM 对象会让 FastAPI 序列化失败，显式转 dict
    return {"id": p.id, "tenant_id": p.tenant_id, "user_id": p.user_id,
            "rate": float(p.rate or 0), "balance": float(p.balance or 0), "status": p.status}

# 生成推广短链
@router.post("/cps/link")
async def create_link(req: LinkCreateReq, db: AsyncSession = Depends(get_db),
                       _ = Depends(require_permission("cps:create"))):
    code = str(uuid.uuid4())[:16]
    link = CpsLink(promoter_id=req.promoter_id, code=code, target_script_id=req.target_script_id)
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return {"link_code": code, "url": f"/h5/play?cps={code}"}

# 佣金结算
@router.post("/cps/settle")
async def settle_commission(link_id: int, order_id: int, amount: float, db: AsyncSession = Depends(get_db),
                             _ = Depends(require_permission("cps:create"))):
    if amount <= 0 or amount > 10000:
        raise HTTPException(400, "amount 越界")
    res = await db.execute(select(CpsLink).where(CpsLink.id == link_id))
    link = res.scalar_one_or_none()
    if not link:
        return {"err": "链接不存在"}
    res_p = await db.execute(select(CpsPromoter).where(CpsPromoter.id == link.promoter_id))
    promoter = res_p.scalar_one_or_none()
    if not promoter:
        return {"err": "推广人不存在"}
    # rate/balance 是 Numeric(Decimal)，必须用 Decimal 运算，否则 Decimal + float 会 TypeError
    amt = Decimal(str(amount))
    commission = amt * Decimal(str(promoter.rate or 0))
    rec = CpsOrderRecord(link_id=link_id, order_id=order_id, amount=amt, commission=commission, status="settled")
    promoter.balance = Decimal(str(promoter.balance or 0)) + commission
    db.add(rec)
    await db.commit()
    return {"commission": float(commission), "balance": float(promoter.balance)}

# 提现申请
@router.post("/cps/withdraw")
async def apply_withdraw(promoter_id: int, amount: float, bank_info: str, db: AsyncSession = Depends(get_db),
                          _ = Depends(require_permission("cps:create"))):
    raise HTTPException(501, "withdraw frozen: 需先补 owner 校验 + 余额行锁 + 审核流")
    wd = CpsWithdraw(promoter_id=promoter_id, amount=amount, bank_info=bank_info)
    db.add(wd)
    await db.commit()
    return {"msg": "提现申请提交成功"}

# 推广数据
@router.get("/cps/stat")
async def stat(promoter_id: int, db: AsyncSession = Depends(get_db),
                _ = Depends(require_permission("cps:create"))):
    q = select(
        func.sum(CpsOrderRecord.commission).label("total_commission"),
        func.count(CpsOrderRecord.id).label("order_count")
    ).where(CpsOrderRecord.link_id.in_(
        select(CpsLink.id).where(CpsLink.promoter_id == promoter_id)
    ))
    res = await db.execute(q)
    row = res.one()
    # Row 对象同样不能直接序列化
    return {"total_commission": float(row.total_commission or 0), "order_count": int(row.order_count or 0)}
