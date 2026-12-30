from sqlalchemy.sql import func
"""工作流模板化 + 批量出片（对标竞品「节点工作流 / 模板复用 / 批量生产」）。

两层模型：
  - WorkflowTemplate：一条可复用的节点/分镜流程（nodes/edges/全局默认参数），
    可从现有画布快照另存为模板，也可直接新建。实例化时复制成新画布。
  - WorkflowBatch：一次批量出片批次。基于某个模板，把每组素材（角色/场景/音色）
    替换进模板的镜头槽位，批量生成 ProdShot 并逐条入队渲染。

与 ProdShot 的关系：模板只存「镜头定义骨架」，批量出片时才落地为真实镜头；
批次记录每组替换、镜头清单与进度，便于回看与失败重跑。
"""
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String, Text

from src.db.database import Base


class WorkflowTemplate(Base):
    """可复用的工作流/分镜模板。"""

    __tablename__ = "workflow_template"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    category = Column(String(40), default="")              # 剧情类型/场景分类，便于检索
    # 节点/镜头骨架：[{id, label, category, prompt, dialogue, duration_sec, aspect, config}]
    nodes = Column(JSON, default=list)
    edges = Column(JSON, default=list)                    # 连线（节点间顺序/依赖）
    # 全局默认：{aspect, duration_sec, provider, model_id, quality}
    config = Column(JSON, default=dict)
    meta = Column(JSON, default=dict)
    # 系统预置模板：租户可读，不可删除/覆盖
    is_system = Column(Boolean, default=False)
    # 模板是否允许复用到其他剧目；False 时仅在所属剧目内实例化/批量
    cross_drama = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=datetime.utcnow)


class WorkflowBatch(Base):
    """一次批量出片批次。"""

    __tablename__ = "workflow_batch"

    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_DONE = "done"
    STATUS_PARTIAL = "partial"
    STATUS_FAILED = "failed"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    template_id = Column(Integer, nullable=False, index=True)
    drama_id = Column(Integer, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    status = Column(String(16), default=STATUS_PENDING, index=True)
    # 每组素材绑定：[{character_ids:[..], scene_id, voice_id, note}]，长度对齐模板镜头槽位
    replacements = Column(JSON, default=list)
    # 生成镜头清单：[{shot_id, seq, title, character_ids, scene_id, status}]
    shots = Column(JSON, default=list)
    total = Column(Integer, default=0)
    done = Column(Integer, default=0)
    failed = Column(Integer, default=0)
    error = Column(Text, default="")
    created_at = Column(DateTime, server_default=func.now())
    finished_at = Column(DateTime, nullable=True)
