from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime
from datetime import datetime
from src.db.database import Base

class CanvasShare(Base):
    __tablename__ = "canvas_share"

    id = Column(Integer, primary_key=True, index=True)
    canvas_id = Column(Integer, nullable=False)
    share_code = Column(String(64), unique=True, nullable=False, comment="分享码")
    password = Column(String(64), nullable=True, comment="访问密码，为空不需要密码")
    readonly = Column(Boolean, default=True, comment="是否只读")
    expire_at = Column(DateTime, nullable=True, comment="过期时间")
    created_at = Column(DateTime, server_default=func.now())
