from sqlalchemy.sql import func
"""开放平台 API Key（P0-3）。

对外接入（第三方系统 / Agent / 插件）不走登录 JWT，改用长期 API Key：
  - 创建时生成明文 token（`drk_<32hex>`），仅本次响应返回一次；
  - 库里只存 SHA-256 哈希与可见前缀，明文不落库；
  - 校验时对请求头 token 做同样哈希后比对，命中 active 且未过期才放行。

scopes 预留细粒度授权（如 shots:write / shots:read / batches:read），
当前开放端点先按 Key 是否有效放行，scope 校验在依赖里留钩子。
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text

from src.db.database import Base


class ApiKey(Base):
    __tablename__ = "api_key"

    STATUS_ACTIVE = "active"
    STATUS_REVOKED = "revoked"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    name = Column(String(120), nullable=False)
    note = Column(Text, default="")
    # 可见前缀（如 drk_a1b2c3d4），用于在列表里辨认是哪把 Key
    prefix = Column(String(16), nullable=False, index=True)
    # token 的 SHA-256 十六进制哈希；明文不入库
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    scopes = Column(JSON, default=list)
    status = Column(String(16), default=STATUS_ACTIVE, index=True)
    last_used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
