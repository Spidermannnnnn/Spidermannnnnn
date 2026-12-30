from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func
from src.db.database import Base

class LiveBranchLog(Base):
    __tablename__ = "live_branch_log"
    id = Column(Integer, primary_key=True, index=True)
    stream_id = Column(Integer, nullable=False, comment="直播间ID")
    canvas_id = Column(Integer, nullable=False, comment="画布ID")
    rule_id = Column(Integer, nullable=False, comment="触发的分支规则ID")
    source_node_id = Column(String(128), nullable=False, comment="源节点")
    target_node_id = Column(String(128), nullable=False, comment="跳转目标节点")
    danmaku_text = Column(Text, nullable=False, comment="原始弹幕内容")
    keyword_hit = Column(String(64), nullable=False, comment="命中的关键词")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
