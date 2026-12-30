from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func
from src.db.database import Base


class Bgm(Base):
    __tablename__ = "bgm"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    url = Column(String(255), nullable=True)
    duration = Column(Integer, nullable=True)
    remark = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
