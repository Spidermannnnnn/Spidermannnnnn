from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.config import settings


def _num(v: Any) -> float:
    """Decimal / str / None -> float，专治 asyncpg 吐 Decimal 把 float 字段噎住"""
    if v is None:
        return 0.0
    return float(v)


_MAX = float(getattr(settings, "RECHARGE_MAX", 10000) or 10000)   # 🔒 模块级裹死, 进 Field 的必是 float


class _MoneyIn(BaseModel):
    """🔒 入参公共底座 —— 纯配置, 一个 validator 都不许挂这儿(爹身上没 amount)"""
    model_config = ConfigDict(str_strip_whitespace=True)


class RechargeCreate(_MoneyIn):
    amount: float = Field(..., gt=0, le=_MAX)          # 🔒 化石 5000 退休
    tenant_id: Optional[int] = None
    user_id: Optional[int] = None                      # ⚠ handler 用 user.id 盖死
    pay_method: Optional[str] = None
    plan_id: Optional[int] = None

    @field_validator("amount", mode="before")
    @classmethod
    def _amount_decimal_safe(cls, v):
        return _num(v) if v is not None else v


class PersonalCreateIn(_MoneyIn):
    amount: float = Field(..., gt=0, le=_MAX)          # 🔒 第二只化石
    channel: str = Field(default="wechat_personal",
                         pattern="^(wechat_personal|alipay_personal|wxpay|alipay|mock)$")

    @field_validator("amount", mode="before")
    @classmethod
    def _amount_decimal_safe(cls, v):
        return _num(v) if v is not None else v


class ProofIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    order_no: str = Field(..., min_length=4, max_length=64)
    proof_url: str = Field(default="", max_length=512)
    channel_txn_id: str = Field(default="", max_length=128)


class RechargeOut(BaseModel):
    """🔒 裸 BaseModel, 一个字都不许继承上面的 In"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str
    amount: float = Field(ge=0)
    status: str
    tenant_id: int = 0
    user_id: int
    plan_id: Optional[int] = None
    pay_method: Optional[str] = None
    pay_tail: Optional[float] = None
    channel_txn_id: Optional[str] = None
    proof_url: Optional[str] = None
    pay_time: Optional[datetime] = None
    created_at: Optional[datetime] = None

    # —— 融合自 pay_order（方案 C 第一步补列，旧数据取默认/None） ——
    order_type: Optional[str] = None
    channel: Optional[str] = None
    external_trade_no: Optional[str] = None
    manual_operator_id: Optional[int] = None
    manual_reason: Optional[str] = None
    paid_at: Optional[datetime] = None
    refunded_at: Optional[datetime] = None
    refund_reason: Optional[str] = None
    currency: Optional[str] = None
    meta: Optional[dict] = None

    @field_validator("amount", "pay_tail", mode="before")
    @classmethod
    def _decimal_safe(cls, v):
        return _num(v) if v is not None else v


class RechargePage(BaseModel):
    list: list[RechargeOut]
    total: int
    page: int
    size: int