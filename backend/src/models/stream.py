from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from src.db.database import Base
from datetime import datetime

class StreamRoom(Base):
    __tablename__ = "stream_room"
    id = Column(Integer, primary_key=True, index=True)
    stream_id = Column(String(100), unique=True, index=True, nullable=False)
    title = Column(String(100), default="")
    is_recording = Column(Boolean, default=False)
    record_path = Column(String(200), default="")
    created_at = Column(DateTime, server_default=func.now())
