from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Text, DateTime
from datetime import datetime
from src.db.database import Base


class AsrTask(Base):
    __tablename__ = "asr_task"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String(100), unique=True, index=True, nullable=False)
    status = Column(String(20), default="pending")
    file_name = Column(String(255), nullable=True)
    audio_url = Column(String(255), nullable=True)
    result_text = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
