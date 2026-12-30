from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, Float, String, Boolean, ForeignKey, DateTime, Numeric
from sqlalchemy.orm import relationship
from datetime import datetime
from src.db.database import Base


class WalletRecord(Base):
    __tablename__ = "wallet_record"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    wallet_id = Column(Integer, ForeignKey("wallet.id"), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False, comment="变动金额，正数加、负数扣")
    balance_after = Column(Numeric(12, 2), nullable=False, comment="变动后余额")
    type = Column(String(32), nullable=False, comment="recharge / consume / refund / admin_adjust")
    relate_order_no = Column(String(64), nullable=True, comment="关联订单号")
    remark = Column(String(255), nullable=True)
    is_sandbox = Column(Boolean, nullable=True, default=False,
                        comment="沙箱/测试流水标记，对账时剔除")
    created_at = Column(DateTime, server_default=func.now())
