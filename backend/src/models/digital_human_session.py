"""数字人直播会话：一次"AI 数字人主播"的完整生命周期。

把 avatar（数字人）+ canvas（互动剧本画布）+ stream（直播间）三者串起来，
记录当前播放到哪个节点、已播镜头数、运行状态。
"""
from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.sql import func
from sqlalchemy import DateTime

from src.db.database import Base


class DigitalHumanSession(Base):
    __tablename__ = "digital_human_session"

    id = Column(Integer, primary_key=True, index=True)
    stream_id = Column(Integer, nullable=False, index=True)  # 关联直播间
    avatar_id = Column(Integer, nullable=False)              # 数字人
    canvas_id = Column(Integer, nullable=False)              # 互动剧本画布
    current_node_id = Column(String(64), nullable=True)      # 当前节点
    played_shots = Column(Integer, default=0)                # 已播镜头数
    status = Column(String(32), default="idle")              # idle / running / paused / stopped
    last_video_url = Column(String(512), nullable=True)      # 最近生成的镜头视频
    detail = Column(Text, nullable=True)                     # 运行日志/异常
    user_id = Column(Integer)
    tenant_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
