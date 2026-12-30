from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, DateTime
from src.db.database import Base
from datetime import datetime

class Danmaku(Base):
    __tablename__ = "danmaku"
    id = Column(Integer, primary_key=True, index=True)
    stream_id = Column(String(100), index=True, nullable=False)
    username = Column(String(50), nullable=False)
    text = Column(String(200), nullable=False)
    color = Column(String(20), default="#ffffff")
    created_at = Column(DateTime, server_default=func.now())
