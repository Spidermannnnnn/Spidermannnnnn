from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Text, DateTime
from datetime import datetime
from src.db.database import Base

class TaskRecord(Base):
    __tablename__ = "task_record"
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String(64), unique=True, index=True)
    status = Column(String(20), default="running")
    progress = Column(Integer, default=0)
    video_url = Column(String(255), nullable=True)
    nodes_json = Column(Text, nullable=False)
    edges_json = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())