from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from src.db.database import Base
from datetime import datetime

class RedeemCode(Base):
    __tablename__ = "redeem_code"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), unique=True, index=True, nullable=False)
    add_render_minutes = Column(Float, default=0.0)
    add_cloud_seconds = Column(Float, default=0.0)
    add_storage_gb = Column(Float, default=0.0)
    is_used = Column(Boolean, default=False)
    # 与 User.tenant_id（int）保持一致，统一整型
    used_by_tenant_id = Column(Integer, index=True)
    used_at = Column(DateTime)
    expire_at = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
