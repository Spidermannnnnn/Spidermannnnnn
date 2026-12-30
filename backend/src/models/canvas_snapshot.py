from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from datetime import datetime
from src.db.database import Base

class CanvasSnapshot(Base):
    __tablename__ = "canvas_snapshot"

    id = Column(Integer, primary_key=True, index=True)
    canvas_id = Column(Integer, ForeignKey("canvas.id"), nullable=False)
    title = Column(String(128), nullable=False, comment="快照备注")
    nodes = Column(Text, nullable=True)
    edges = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
