from sqlalchemy import Column, Integer, String, Text, JSON, ForeignKey
from src.db.database import Base

class ScriptGenTask(Base):
    __tablename__ = "script_gen_task"
    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False)
    prompt = Column(Text, nullable=False)
    result_json = Column(JSON, default=dict)
    status = Column(String(20), default="pending")
