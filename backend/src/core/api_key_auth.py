"""开放平台 API Key 鉴权依赖（P0-3）。

对外接入不走登录 JWT：请求头 `X-API-Key: <token>` 或 `Authorization: Bearer <token>`。
依赖校验 Key 状态/有效期后，把 Key 记录交给开放路由；同时构造一个与
`get_current_user` 同形的主体（含 id / tenant_id），复用既有计费与租户口径。
"""
from __future__ import annotations

import hashlib
from types import SimpleNamespace
from datetime import datetime

from fastapi import HTTPException, Request, status

from src.db.database import AsyncSessionLocal
from src.models.api_key import ApiKey


def hash_token(token: str) -> str:
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def _extract_token(request: Request) -> str | None:
    token = request.headers.get("X-API-Key")
    if token:
        return token.strip()
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip()
    return None


async def get_api_key(request: Request) -> ApiKey:
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少 API Key（X-API-Key 或 Authorization: Bearer）",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_hash = hash_token(token)
    async with AsyncSessionLocal() as sess:
        from sqlalchemy import select
        res = await sess.execute(select(ApiKey).where(ApiKey.token_hash == token_hash))
        key = res.scalar_one_or_none()
        if not key or key.status != ApiKey.STATUS_ACTIVE:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API Key 无效或已吊销")
        if key.expires_at and key.expires_at < datetime.utcnow():
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API Key 已过期")
        key.last_used_at = datetime.utcnow()
        await sess.commit()
        return key


def api_principal(key: ApiKey) -> SimpleNamespace:
    """与登录用户同形的主体，供 tenant_of / 既有计费口径复用。"""
    return SimpleNamespace(id=key.user_id, tenant_id=key.tenant_id, username=key.name)


async def require_scope(key: ApiKey, scope: str) -> None:
    """预留细粒度授权钩子：Key 未声明该 scope 时拒绝。当前默认放行。"""
    scopes = key.scopes or []
    if scopes and scope not in scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"缺少授权范围：{scope}")
