from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Numeric
from datetime import datetime
from src.db.database import Base

class Bill(Base):
    __tablename__ = "bill"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    desc = Column(String(128), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    created_at = Column(DateTime, server_default=func.now())

class PackagePlan(Base):
    __tablename__ = "package_plan"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(64), nullable=False)
    price = Column(Numeric(12, 2), nullable=False)
    quota = Column(String(255), nullable=True)
