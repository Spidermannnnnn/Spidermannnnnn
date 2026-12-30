from sqlalchemy import Column, Integer, String, DateTime
from src.db.database import Base
import datetime

class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    action = Column(String(255))
    created_at = Column(DateTime, default=datetime.datetime.now)
