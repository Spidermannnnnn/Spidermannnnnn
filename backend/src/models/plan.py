from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Numeric
from src.db.database import Base
from datetime import datetime

class Plan(Base):
    __tablename__ = "plans"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), nullable=False)
    price_month = Column(Numeric(12, 2), nullable=False)
    price_year = Column(Numeric(12, 2), nullable=False)
    render_minutes = Column(Integer, default=0)
    cloud_seconds = Column(Integer, default=0)   # 套餐内含的云端出片秒数（单独计量，不吃分钟）
    storage_gb = Column(Integer, default=0)
    ai_count = Column(Integer, default=0)
    sub_account_max = Column(Integer, default=1)
    is_free = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
