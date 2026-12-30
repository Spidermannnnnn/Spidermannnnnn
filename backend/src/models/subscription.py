from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from src.db.database import Base
from datetime import datetime

class UserSubscription(Base):
    __tablename__ = "user_subscription"
    id = Column(Integer, primary_key=True, index=True)
    # 与 User.tenant_id（int）保持一致，统一用整数类型，避免 varchar=int 比较报错
    tenant_id = Column(Integer, index=True, nullable=False)
    plan_id = Column(Integer, ForeignKey("plans.id"))
    remaining_render_minutes = Column(Float, default=0.0)
    # 云端（API 出片）按秒单独计量，不吃渲染分钟：云端单价 36 元/分钟起，混进套餐必亏
    remaining_cloud_seconds = Column(Float, default=0.0)
    remaining_storage_gb = Column(Float, default=0.0)
    expire_at = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    plan = relationship("Plan")

class BillingRecord(Base):
    __tablename__ = "billing_record"
    id = Column(Integer, primary_key=True, index=True)
    # 同上：租户 ID 统一为整型
    tenant_id = Column(Integer, index=True, nullable=False)
    task_id = Column(String(64), index=True)
    consume_type = Column(String(20)) # render / storage
    consume_minutes = Column(Float, default=0.0)
    consume_seconds = Column(Float, default=0.0)
    consume_gb = Column(Float, default=0.0)
    remark = Column(String(200))
    created_at = Column(DateTime, server_default=func.now())
