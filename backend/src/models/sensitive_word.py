from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from src.db.database import Base
from datetime import datetime

class SensitiveWord(Base):
    __tablename__ = "sensitive_words"
    id = Column(Integer, primary_key=True, index=True)
    word = Column(String(100), nullable=False, comment="敏感词")
    enable = Column(Boolean, default=True, comment="是否启用")
    created_at = Column(DateTime, server_default=func.now())
