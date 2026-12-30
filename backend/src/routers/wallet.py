from fastapi import APIRouter, Depends, Query, HTTPException
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.money import q2
from src.core.wallet_service import apply_wallet, InsufficientBalanceError
from src.core.scope import scope_ids                      # ★ 新增：令牌是唯一真相
from src.db.database import AsyncSessionLocal
from src.models.wallet import Wallet
from src.schemas.wallet import WalletOut, WalletAdjust
from src.core.auth import get_current_user
from typing import Optional

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

@router.get("", response_model=WalletOut)
async def get_wallet(
    tenant_id: int | None = None,
    user_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    # ★ 原 26/27/28/29 四行（那个 "and not is_superuser" 的客气话）整坨删掉，换这一行
    tenant_id, user_id = scope_ids(user, tenant_id, user_id, "wallet")
    stmt = select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user_id)
    wallet = await db.scalar(stmt)
    if not wallet:
        # ★ 不许再凭空捏钱包（一夜捏出个 tenant_id=999 的幽灵账本）
        raise HTTPException(404, "wallet not found")
    return wallet

ADJUST_CAP = Decimal("100000")

@router.post("/adjust", response_model=WalletOut)
async def adjust_wallet(
    data: WalletAdjust,
    tenant_id: int | None = None,
    user_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user),
    type: str = "admin_adjust",
    relate_order_no: str | None = None
):
    # ★ 原 51/52/53/54 四行删掉，换这一行
    tenant_id, user_id = scope_ids(user, tenant_id, user_id, "wallet")
    # ★ admin_adjust 是印钞口: 只有超管能调, 普通用户调账一律 403
    if type == "admin_adjust" and not getattr(user, "is_superuser", False):
        raise HTTPException(403, "admin_adjust requires superuser")
    # ★ type 锁死 admin_adjust: recharge 只能由支付回调写, 不许手工记
    if type != "admin_adjust":
        raise HTTPException(400, "bad adjust type")

    try:
        amt = q2(data.amount)
    except Exception:
        raise HTTPException(400, "bad amount")
    if amt == 0:
        raise HTTPException(400, "amount must not be zero")
    if abs(amt) > ADJUST_CAP:
        raise HTTPException(400, "amount exceeds cap 100000")

    try:
        await apply_wallet(
            db, tenant_id=tenant_id, user_id=user_id,
            amount=amt, record_type=type,
            order_no=relate_order_no, remark=data.remark,
        )
    except InsufficientBalanceError as e:
        raise HTTPException(
            400,
            f"insufficient balance: current {q2(e.balance)}, cannot deduct {abs(amt)}",
        )
    await db.commit()
    wallet = await db.scalar(
        select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user_id)
    )
    return wallet
