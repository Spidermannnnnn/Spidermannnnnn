from sqlalchemy.sql import func
"""画布团队成员：多人协同的角色授权。

对比只读分享码（canvas_share，外链访客）：本表是登录成员的持续授权，
角色 owner / editor / viewer 分别对应 可管理 / 可编辑 / 仅查看。
实时协同（光标/OT 合并）不在本层，本层只解决「谁能进、能改什么」。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint

from src.db.database import Base


class CanvasMember(Base):
    __tablename__ = "canvas_member"
    __table_args__ = (UniqueConstraint("canvas_id", "user_id", name="uq_canvas_member"),)

    id = Column(Integer, primary_key=True, index=True)
    canvas_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    # owner / editor / viewer
    role = Column(String(16), nullable=False, default="viewer")
    invited_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
