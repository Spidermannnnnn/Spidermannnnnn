from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from datetime import datetime
from src.db.database import Base

class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    contact_email = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
