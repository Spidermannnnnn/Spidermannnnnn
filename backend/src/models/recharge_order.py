from sqlalchemy import Column, Integer, String, DateTime, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func
from src.db.database import Base


class RechargeOrder(Base):
    __tablename__ = "recharge_orders"
    __table_args__ = (
        UniqueConstraint("channel_txn_id", name="uk_recharge_channel_txn"),
    )

    id = Column(Integer, primary_key=True, index=True)
    order_no = Column(String(64), unique=True, index=True, nullable=False)
    tenant_id = Column(Integer, nullable=False, default=0)
    user_id = Column(Integer, nullable=False, index=True)
    plan_id = Column(Integer, nullable=True)
    amount = Column(Numeric(12, 2), nullable=False)
    pay_tail = Column(Numeric(12, 2), nullable=True)          # 含尾数应付（个人收款对账用）
    channel_txn_id = Column(String(128), nullable=True)       # 平台/监听端流水号，幂等键
    proof_url = Column(String(512), nullable=True)            # 付款凭证（融合 pay_order.transfer_screenshot）
    pay_method = Column(String(32), nullable=True)
    status = Column(String(32), default="pending", index=True)  # pending/success/failed/closed/refunded
    pay_time = Column(DateTime(timezone=True), nullable=True)  # 现役列，第一步保留；paid_at 为统一映射列

    # —— 融合自 pay_order（方案 C 第一步补列，现役下单/回调链路暂不读写） ——
    order_type = Column(String(32), nullable=False, default="recharge", server_default="recharge")
    channel = Column(String(32), nullable=False, default="personal_manual", server_default="personal_manual")
    external_trade_no = Column(String(128), nullable=True)
    manual_operator_id = Column(Integer, nullable=True)
    manual_reason = Column(String(256), nullable=True)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    refunded_at = Column(DateTime(timezone=True), nullable=True)
    refund_reason = Column(String(256), nullable=True)
    currency = Column(String(8), nullable=False, default="CNY", server_default="CNY")
    meta = Column(JSONB, nullable=False, server_default=func.text("'{}'::jsonb"), default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
