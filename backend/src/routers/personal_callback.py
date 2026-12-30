# -*- coding: utf-8 -*-
"""POST /api/v1/pay/notify/personal —— 个人收款自动回调（安卓监听端打）

修复清单:
  🔒1 装饰器改相对路径 + router 不写死全路径, 治 "/api/v1/pay/api/v1/pay/..." 套娃 404
  🔒2 幂等主战场从进程内 set 挪到「锁订单 + status==success 就 return」
  🔒3 入账全程 with_for_update + 事务包住, 多 worker / 双实例不双花
  🔒4 dev-sim 必须对齐 pay_tail, 不然验钱路随便敲个数就到账
  🔒5 utcnow() -> datetime.now(timezone.utc)
  🔒6 2026-12-24: secret 不再回退公开默认值; nonce 去重挪到 Redis(多 worker 可靠)
"""
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from src.config import settings
from src.core.deps import dev_only
from src.core.nonce import check_and_mark
from src.core.personal_notify import credit, verify
from src.db.database import AsyncSessionLocal
from src.models.recharge_order import RechargeOrder

logger = logging.getLogger("personal_notify")

# 🔒1 只给 tags, 前缀统一由 main.py 的 include_router(prefix="/api/v1/pay") 给
router = APIRouter(tags=["personal-notify"])

# 🔒6 进程内 _seen 已废弃 —— 去重逻辑挪到 src/core/nonce.py (Redis 主从)
NONCE_TTL_SEC = 300


class PersonalNotify(BaseModel):
    channel: str            # wechat_personal / alipay_personal
    order_no: str
    channel_txn_id: str = ""
    amount: str
    paid_at: str = ""
    payer_hint: str = ""


@router.post("/pay/notify/personal")
async def personal_callback(req: Request):
    raw = (await req.body()).decode("utf-8")
    ts = req.headers.get("X-Timestamp", "")
    nonce = req.headers.get("X-Nonce", "")
    sig = req.headers.get("X-Sign", "")

    # ---- 第一层：验签（伪造挡在这）----
    ok, why = verify(ts, nonce, raw, sig)
    if not ok:
        logger.warning("notify reject: %s", why)
        raise HTTPException(401, detail=why)

    # ---- 第二层：nonce 去重（重放挡在这）----
    # Redis SETNX 原子判重; 多 worker / 多实例共享同一份状态
    ok_nonce, why_nonce = check_and_mark(nonce, NONCE_TTL_SEC)
    if not ok_nonce:
        logger.info("notify duplicate: %s nonce=%s", why_nonce, nonce[:16])
        # 重放返回 200 —— 安卓监听端收非 2xx 会重试, 别制造重试风暴
        return {"code": 0, "msg": "duplicate nonce ignored"}

    # ---- 第三层：锁订单 + status 判重（并发双花挡在这）----
    try:
        payload = json.loads(raw)
        order_no = str(payload.get("order_no", "")).strip()
        txn_id = str(payload.get("channel_txn_id", "")).strip()
        pay_method = str(payload.get("channel", "")).strip()
    except Exception:
        raise HTTPException(400, detail="body 不是合法 JSON")

    if not order_no:
        raise HTTPException(400, detail="缺少 order_no")

    async with AsyncSessionLocal() as db:
        async with db.begin():
            order = await db.scalar(
                select(RechargeOrder)
                .where(RechargeOrder.order_no == order_no)
                .with_for_update()
            )
            if not order:
                raise HTTPException(404, detail="order not found")

            # 🔒2 幂等落点: 已 success 直接返回, 不重复入账
            if order.status == "success":
                return {"code": 0, "msg": "already processed"}

            if order.status != "pending":
                raise HTTPException(
                    400, detail=f"订单状态不可回调：{order.status}"
                )

            # 尾数金额校验: 监听端传来的金额必须精确等于 pay_tail
            try:
                got = Decimal(str(payload.get("amount", "0"))).quantize(Decimal("0.01"))
            except Exception:
                raise HTTPException(400, detail="金额参数非法")

            expect = Decimal(order.pay_tail or order.amount).quantize(Decimal("0.01"))
            if got != expect:
                logger.warning(
                    "notify amount mismatch: order=%s got=%s expect=%s",
                    order_no, got, expect,
                )
                raise HTTPException(400, detail="金额不一致")

            ok_credit = await credit(order, db, pay_method, txn_id)
            if not ok_credit:
                raise HTTPException(400, detail="入账校验失败")

    logger.info("notify ok: order=%s amount=%s", order_no, expect)
    return {"code": 0, "msg": "success", "order_no": order_no}


# 🔒4 dev-sim 保持注释状态 —— 沙箱期已无真实渠道, 解注释前必须对齐 pay_tail 验钱
# @router.post("/pay/notify/personal/dev-sim")
# async def personal_dev_sim(req: Request):
#     ...