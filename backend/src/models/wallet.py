from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, Float, DateTime, UniqueConstraint, Numeric
from datetime import datetime
from src.db.database import Base


class Wallet(Base):
    """用户钱包

    唯一口径必须是 (tenant_id, user_id)：一个租户下可以有多个用户，
    每个用户各有一个钱包。早期版本把 tenant_id 单独建成唯一索引，
    导致同一租户只能存在一个钱包（第二个用户注册即撞约束）。
    """

    __tablename__ = "wallet"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uk_wallet_tenant_user"),
    )

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    balance = Column(Numeric(12, 2), default=0.0, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=datetime.utcnow)
