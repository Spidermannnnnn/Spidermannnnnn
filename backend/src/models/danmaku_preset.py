from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from src.db.database import Base


class DanmakuPreset(Base):
    """直播间预设弹幕快捷短语"""
    __tablename__ = "danmaku_preset"

    id = Column(Integer, primary_key=True, index=True)
    content = Column(String(255), nullable=False, comment="弹幕文本")
    color = Column(String(32), default="#ffffff", comment="弹幕颜色")
    emoji = Column(String(32), default="", comment="附带表情")
    sort = Column(Integer, default=0, comment="排序，越小越靠前")
    user_id = Column(Integer, nullable=True)
    tenant_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
