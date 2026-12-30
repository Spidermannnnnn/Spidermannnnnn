import uuid
from decimal import Decimal
from src.core.money import D, q2
from sqlalchemy.ext.asyncio import AsyncSession
from src.models import CpsInvite, CpsCommissionRecord, UserOrder, Drama
from src.config import settings

COMMISSION_RATE = D(settings.CPS_RATE) if settings.CPS_RATE else D("0.12")

async def gen_invite_code() -> str:
    return uuid.uuid4().hex[:12]

async def bind_invite(db: AsyncSession, inviter_id: int, invitee_id: int, drama_id: int | None):
    code = await gen_invite_code()
    rec = CpsInvite(
        inviter_user_id=inviter_id,
        invitee_user_id=invitee_id,
        invite_code=code,
        drama_id=drama_id
    )
    db.add(rec)
    await db.commit()
    return code

async def create_commission(db: AsyncSession, order: UserOrder, buyer_id: int):
    from sqlalchemy import text
    inv = await db.execute(
        text("select * from cps_invites where invitee_user_id = :uid and (drama_id = :did or drama_id is null) limit 1"),
        {"uid": buyer_id, "did": order.drama_id}
    )
    invite = inv.scalar_one_or_none()
    if not invite:
        return None
    drama = await db.get(Drama, order.drama_id)
    commission = q2(D(drama.price) * COMMISSION_RATE)
    cr = CpsCommissionRecord(
        order_id=order.id,
        inviter_id=invite.inviter_user_id,
        buyer_id=buyer_id,
        drama_id=order.drama_id,
        amount=commission,
        rate=COMMISSION_RATE
    )
    db.add(cr)
    await db.commit()
    return cr
