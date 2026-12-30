from sqlalchemy import Column, Integer, String, Text
from src.db.database import Base
import datetime

class Script(Base):
    __tablename__ = "script"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200))
    topic = Column(String(200))
    style = Column(String(32))
    ep_count = Column(Integer)
    content = Column(Text)
    user_id = Column(Integer)
    tenant_id = Column(Integer, nullable=True)
    created_at = Column(String, default=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
