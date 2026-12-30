from sqlalchemy.sql import func
"""Agent 一键编排（P1-1）：剧本 → 自动拆镜 → 绑素材 → 批量出片。

一条编排任务链把既有能力串成闭环：
  - 解析剧本文本（复用剧本拆分思路，纯函数可单测）；
  - 按角色名/场景名匹配同租户资产，绑定到镜头草稿；
  - 落地为 ProdShot（draft），可选择是否立即批量入队出片；
  - 任务记录每个阶段（steps）与镜头清单（shots），支持补跑 / 重跑。

与 WorkflowBatch 的区别：
  - WorkflowBatch 是「模板骨架 → 素材替换组」；
  - AgentRun 是「自由文本剧本 → 自动拆镜 → 素材自动匹配」，面向一键出片。
镜头的额度预扣、通道解析、Celery 调度仍复用 production._enqueue，不在本模块重复计费。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text

from src.db.database import Base


class AgentRun(Base):
    """一次 Agent 一键编排任务。"""

    __tablename__ = "agent_run"

    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_DONE = "done"
    STATUS_PARTIAL = "partial"
    STATUS_FAILED = "failed"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    drama_id = Column(Integer, nullable=False, index=True)
    script_id = Column(Integer, nullable=True, index=True)
    name = Column(String(200), nullable=False)

    status = Column(String(16), default=STATUS_PENDING, index=True)

    # 解析出的原始镜头草稿（落地前的解析结果，便于回看 / 手动调整）
    source = Column(JSON, default=list)
    # 编排配置：{auto_enqueue, quality, provider, model_id, aspect, episode}
    config = Column(JSON, default=dict)
    # 阶段进度：[{key, label, status, note}]，status ∈ pending/running/done/failed
    steps = Column(JSON, default=list)
    # 落地镜头清单：[{shot_id, seq, title, character_ids, scene_id, status}]
    shots = Column(JSON, default=list)

    total = Column(Integer, default=0)
    done = Column(Integer, default=0)
    failed = Column(Integer, default=0)
    error = Column(Text, default="")

    created_at = Column(DateTime, server_default=func.now())
    finished_at = Column(DateTime, nullable=True)
