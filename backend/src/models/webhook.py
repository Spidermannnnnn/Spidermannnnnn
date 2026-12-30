from sqlalchemy.sql import func
"""Webhook 事件回调（P1-2）。

两层模型：
  - WebhookSubscription：租户登记的第三方回调订阅（URL、订阅事件、签名密钥、状态）。
  - WebhookDelivery：每次事件投递记录，便于排查失败与重试。

事件类型：
  shot.ready    镜头出片成功
  shot.failed   镜头出片失败
  batch.done    工作流批次完成（含部分成功）
  agent.done    Agent 编排任务完成

签名：HMAC-SHA256(secret, payload)，投递头 `X-Webhook-Signature: sha256=<hex>`，
另带 `X-Webhook-Event`、`X-Webhook-Timestamp`。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text

from src.db.database import Base


class WebhookSubscription(Base):
    __tablename__ = "webhook_subscription"

    STATUS_ACTIVE = "active"
    STATUS_DISABLED = "disabled"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    name = Column(String(120), nullable=False)
    url = Column(String(1024), nullable=False)
    # 订阅事件列表：["shot.ready", ...]；空列表视为订阅全部事件（向后兼容）
    events = Column(JSON, default=list)
    # HMAC 签名密钥（创建时生成，可轮换）
    secret = Column(String(128), nullable=False)
    # 自定义附加头（如鉴权 token）
    headers = Column(JSON, default=dict)
    status = Column(String(16), default=STATUS_ACTIVE, index=True)
    fail_count = Column(Integer, default=0)
    last_triggered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class WebhookDelivery(Base):
    __tablename__ = "webhook_delivery"

    STATUS_PENDING = "pending"
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"
    STATUS_RETRYING = "retrying"

    id = Column(Integer, primary_key=True, index=True)
    subscription_id = Column(Integer, nullable=False, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    event_type = Column(String(40), nullable=False, index=True)
    payload = Column(JSON, default=dict)
    status = Column(String(16), default=STATUS_PENDING, index=True)
    attempts = Column(Integer, default=0)
    response_code = Column(Integer, nullable=True)
    error = Column(Text, default="")
    created_at = Column(DateTime, server_default=func.now())
    delivered_at = Column(DateTime, nullable=True)
