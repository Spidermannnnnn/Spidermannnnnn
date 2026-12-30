from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func
from src.db.database import Base


class LiveAuditLog(Base):
    """直播间操作审计：谁、什么时候、做了什么操作（手动切镜头 / 弹幕自动分支 / 启停直播）"""
    __tablename__ = "live_audit_log"

    id = Column(Integer, primary_key=True, index=True)
    stream_id = Column(Integer, nullable=False, index=True, comment="直播间ID")
    canvas_id = Column(Integer, nullable=True, comment="画布ID")
    # manual_switch=主播手动切镜头 / auto_branch=弹幕命中分支 / start=开播 / stop=停播
    action = Column(String(32), nullable=False)
    operator_id = Column(Integer, nullable=True, comment="操作人ID，系统自动记 0")
    operator_name = Column(String(64), nullable=True, comment="操作人名称")
    source_node_id = Column(String(128), nullable=True)
    target_node_id = Column(String(128), nullable=True)
    detail = Column(Text, nullable=True, comment="补充说明")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
