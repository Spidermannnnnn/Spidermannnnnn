from sqlalchemy import Column, Integer, String, Text, JSON
from src.db.database import Base
import datetime


class LiveInteractiveNode(Base):
    """
    互动剧本分支规则：
    当直播间弹幕命中 keywords 中任一关键词时，从 source_node_id 镜头跳转到 target_node_id 镜头。
    """
    __tablename__ = "live_interactive_node"

    id = Column(Integer, primary_key=True, index=True)
    canvas_id = Column(Integer, index=True)
    stream_id = Column(Integer, nullable=True, index=True)
    # 触发所在节点（源镜头），可为空表示全局触发
    source_node_id = Column(String(128), nullable=True)
    # 跳转目标节点（目标镜头）
    target_node_id = Column(String(128), nullable=False)
    # 弹幕关键词列表，如 ["666", "复仇"]
    keywords = Column(JSON, default=list)
    # 分支展示名
    label = Column(String(128), nullable=True)
    # 命中权重/优先级，数值越小越优先
    weight = Column(Integer, default=1)
    user_id = Column(Integer)
    tenant_id = Column(Integer, nullable=True)
    created_at = Column(String, default=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
