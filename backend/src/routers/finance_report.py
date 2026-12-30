# ===== src/routers/finance_report.py =====
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.database import AsyncSessionLocal


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
from src.core.auth import get_current_user   # 与 pay.py:11 同源


def require_admin(user=Depends(get_current_user)):
    """与 pay.py:29 完全同口径"""
    if not getattr(user, "is_superuser", False):
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user

router = APIRouter(prefix="/api/v1/admin/finance", tags=["finance-report"])

D = Decimal


def _range(days: int, start, end):
    if start and end:
        s = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        e = datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    else:
        e = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        s = e - timedelta(days=days)
    return s, e


@router.get("/overview")
async def overview(
    days: int = Query(30, ge=1, le=365),
    start: str | None = None,
    end: str | None = None,
    tenant_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    s, e = _range(days, start, end)
    tn = "AND tenant_id = :tid" if tenant_id else ""
    p = {"s": s, "e": e, "tid": tenant_id}

    row = (await db.execute(text(f"""
        SELECT
          COUNT(*) FILTER (WHERE status='confirmed')                 AS ok_cnt,
          COALESCE(SUM(amount) FILTER (WHERE status='confirmed'), 0) AS ok_amt,
          COUNT(*) FILTER (WHERE status='pending')                   AS pend_cnt,
          COALESCE(SUM(amount) FILTER (WHERE status='pending'), 0)   AS pend_amt,
          COUNT(*) FILTER (WHERE status='rejected')                  AS rej_cnt,
          COUNT(*) FILTER (WHERE order_type='recharge'
                            AND status='confirmed')                  AS rc_cnt,
          COUNT(*) FILTER (WHERE order_type='purchase'
                            AND status='confirmed')                  AS buy_cnt
        FROM pay_order
        WHERE created_at >= :s AND created_at < :e
          AND COALESCE(is_sandbox, false) = false {tn}
    """), p)).mappings().first()

    cons = (await db.execute(text(f"""
        SELECT COUNT(*) AS cnt, COALESCE(SUM(-amount), 0) AS amt
        FROM wallet_record
        WHERE type <> 'recharge' AND amount < 0
          AND created_at >= :s AND created_at < :e
          AND COALESCE(is_sandbox, false) = false {tn}
    """), p)).mappings().first()

    ok_amt = D(row["ok_amt"] or 0)
    cons_amt = D(cons["amt"] or 0)
    return {
        "range": {"start": s.isoformat(), "end": e.isoformat()},
        "recharge": {"orders": row["rc_cnt"], "amount": ok_amt},
        "consume": {"orders": cons["cnt"], "amount": cons_amt},
        "pending": {"orders": row["pend_cnt"], "amount": D(row["pend_amt"] or 0)},
        "rejected_orders": row["rej_cnt"],
        "purchase_orders": row["buy_cnt"],
        "net": ok_amt - cons_amt,
    }


@router.get("/daily")
async def daily(
    days: int = Query(30, ge=1, le=365),
    tenant_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    s, e = _range(days, None, None)
    tjoin = "AND o.tenant_id = :tid" if tenant_id else ""
    rows = (await db.execute(text(f"""
        SELECT d::date AS day,
               COUNT(o.id) AS orders,
               COALESCE(SUM(o.amount)
                 FILTER (WHERE o.status='confirmed'), 0) AS amount
        FROM generate_series(:s::date, (:e::date - 1),
                             interval '1 day') d
        LEFT JOIN pay_order o
          ON o.created_at::date = d::date
         AND COALESCE(o.is_sandbox, false) = false {tjoin}
        GROUP BY d::date ORDER BY d::date
    """), {"s": s, "e": e, "tid": tenant_id})).mappings().all()
    return {"items": [dict(r) for r in rows]}


@router.get("/top-users")
async def top_users(
    days: int = Query(30, ge=1, le=365),
    limit: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    s, e = _range(days, None, None)
    rows = (await db.execute(text("""
        SELECT o.user_id, u.username, o.tenant_id,
               COUNT(*)                   AS orders,
               COALESCE(SUM(o.amount), 0) AS total
        FROM pay_order o
        LEFT JOIN users u ON u.id = o.user_id
        WHERE o.status='confirmed' AND o.order_type='recharge'
          AND o.created_at >= :s AND o.created_at < :e
          AND COALESCE(o.is_sandbox, false) = false
        GROUP BY o.user_id, u.username, o.tenant_id
        ORDER BY total DESC LIMIT :lim
    """), {"s": s, "e": e, "lim": limit})).mappings().all()
    return {"items": [dict(r) for r in rows]}
