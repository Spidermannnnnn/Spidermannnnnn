from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Float, DateTime, Numeric
from src.db.database import Base
from datetime import datetime

class GiftRecord(Base):
    __tablename__ = "gift_record"
    id = Column(Integer, primary_key=True, index=True)
    stream_id = Column(String(100), index=True, nullable=False)
    username = Column(String(50), nullable=False)
    gift_name = Column(String(50), nullable=False)
    gift_icon = Column(String(200))
    count = Column(Integer, default=1)
    price = Column(Numeric(12, 2), default=0)
    created_at = Column(DateTime, server_default=func.now())
