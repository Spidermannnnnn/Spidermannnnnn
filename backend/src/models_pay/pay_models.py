"""支付/订单/对账/审计模型（按库表 pay_order / pay_channel / pay_reconcile_log / admin_audit_log 反推重建）。

模型定义早期随文件丢失，曾导致 `No module named 'src.models_pay'` 启动阻断；
本表结构以 information_schema 实测列为准，字段可空/默认值与库列一致。
"""
from sqlalchemy import Column, Integer, String, DateTime, Numeric, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func

from src.db.database import Base


class PayOrder(Base):
    __tablename__ = "pay_order"

    id = Column(Integer, primary_key=True, index=True)
    order_no = Column(String(64), nullable=False, index=True)
    tenant_id = Column(Integer, nullable=False, default=0)
    user_id = Column(Integer, nullable=False, index=True)
    channel = Column(String(32), nullable=True, default=None)
    order_type = Column(String(32), nullable=False, default="recharge")
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(8), nullable=True, default="CNY")
    status = Column(String(16), nullable=True, default="pending", index=True)  # pending/confirmed/refunded/cancelled
    external_trade_no = Column(String(128), nullable=True)
    transfer_screenshot = Column(String(512), nullable=True)
    manual_operator_id = Column(Integer, nullable=True)
    manual_reason = Column(String(256), nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    refunded_at = Column(DateTime(timezone=True), nullable=True)
    refund_reason = Column(String(256), nullable=True)
    meta = Column(JSONB, nullable=True, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=True)


class PayChannel(Base):
    __tablename__ = "pay_channel"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(32), nullable=False, index=True)
    name = Column(String(64), nullable=False)
    is_active = Column(Boolean, nullable=True, default=True)
    config = Column(JSONB, nullable=True, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PayReconcileLog(Base):
    __tablename__ = "pay_reconcile_log"

    id = Column(Integer, primary_key=True, index=True)
    order_no = Column(String(64), nullable=False, index=True)
    action = Column(String(32), nullable=False)
    operator_id = Column(Integer, nullable=False)
    reason = Column(String(256), nullable=True)
    amount = Column(Numeric(12, 2), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_log"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, nullable=False)
    action = Column(String(64), nullable=False)
    target_type = Column(String(32), nullable=True)
    target_id = Column(String(64), nullable=True)
    reason = Column(String(256), nullable=True)
    meta = Column(JSONB, nullable=True, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
