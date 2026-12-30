from sqlalchemy.sql import func
from sqlalchemy import BigInteger, Column, Integer, String, Text, Float, Boolean, DateTime, JSON
from src.db.database import Base
from datetime import datetime

class DramaRenderTask(Base):
    __tablename__ = "drama_render_task"
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String(64), unique=True, index=True, nullable=False)
    tenant_id = Column(String(64), index=True)
    name = Column(String(100), default="未命名短剧")
    # 画布节点拓扑JSON
    flow_graph = Column(JSON, nullable=False)
    status = Column(String(20), default="pending") # pending / running / success / failed
    progress = Column(Float, default=0.0)
    output_path = Column(String(200), default="")
    # 对外产物地址 + 不可变指纹；库只存 url+sha256+size，output_path 仅作落盘定位
    output_url = Column(String(512), default="")
    sha256 = Column(String(128), nullable=True)
    file_size = Column(BigInteger, nullable=True)
    error_msg = Column(Text, default="")
    created_at = Column(DateTime, server_default=func.now())
    finished_at = Column(DateTime)
