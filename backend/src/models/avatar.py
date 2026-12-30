from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime
from src.db.database import Base


class Avatar(Base):
    __tablename__ = "avatar"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(64), nullable=False)
    cover = Column(String(255), nullable=True)
    tts_voice = Column(String(64), nullable=True)
    asr_model = Column(String(64), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
