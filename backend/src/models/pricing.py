from sqlalchemy.sql import func
"""定价配置（P3-1）：模型出片单价后台可配。

口径说明：
  - 全局默认仍来自 settings（SHOT_DRAFT/FINAL_COST_PER_MIN、CLOUD_PRICE/COST_PER_SEC）；
  - 本表存「租户级覆盖」：tenant_id=0 视为全局行，租户行优先于全局行，
    缺省字段回退 settings。估算与计费读取统一走 core.pricing，避免两套单价漂移。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, Integer, String, UniqueConstraint, JSON

from src.db.database import Base


class PricingConfig(Base):
    """单条定价记录（按租户覆盖；tenant_id=0 为全局）。"""

    __tablename__ = "pricing_config"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_pricing_tenant"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    # 本地渲染：按分钟额度单价（样片 / 成片）
    draft_per_min = Column(Float, nullable=True)
    final_per_min = Column(Float, nullable=True)
    # 云端：按秒计价单价（对客）与内部成本单价
    cloud_price_per_sec = Column(Float, nullable=True)
    cloud_cost_per_sec = Column(Float, nullable=True)
    cloud_min_purchase_sec = Column(Integer, nullable=True)
    # 模型梯度单价：{model_id: {draft_per_min, final_per_min, cloud_price_per_sec, cloud_cost_per_sec}}
    # 未在表内配置的模型回退基础单价。
    model_rates = Column(JSON, default=dict)
    note = Column(String(200), default="")
    updated_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=datetime.utcnow)
