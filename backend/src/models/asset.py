from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from src.db.database import Base

class Asset(Base):
    __tablename__ = "asset"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    asset_type = Column(String, nullable=False)
    url = Column(String, nullable=True)
    bucket = Column(String, nullable=True)
    file_key = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
