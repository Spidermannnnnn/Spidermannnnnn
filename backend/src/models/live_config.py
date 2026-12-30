from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from src.db.database import Base
from datetime import datetime

class LiveConfig(Base):
    __tablename__ = "live_config"
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(50), unique=True, nullable=False)
    value = Column(String(100), nullable=False)
    remark = Column(String(200))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=datetime.utcnow)
