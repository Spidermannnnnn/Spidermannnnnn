from sqlalchemy import Column, Integer, String, JSON, ForeignKey
from sqlalchemy.orm import relationship
from src.db.database import Base

class ScriptBranch(Base):
    __tablename__ = "script_branch"
    id = Column(Integer, primary_key=True, index=True)
    script_id = Column(Integer, ForeignKey("script.id"))
    trigger_keywords = Column(JSON, default=[])
    target_canvas_id = Column(Integer)
    weight = Column(Integer, default=1)
    script = relationship("Script", backref="branches")
