from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from src.db.database import Base

class DanmakuBlacklist(Base):
    __tablename__ = "danmaku_blacklist"
    id = Column(Integer, primary_key=True, index=True)
    word = Column(String(128), nullable=False, unique=True, comment="黑名单关键词")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
