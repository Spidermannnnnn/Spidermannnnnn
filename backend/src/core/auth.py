from fastapi import Depends, HTTPException, WebSocket, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from src.config import settings
from src.core.user_cache import get_user_cached

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
# 可选 token：内部服务调用不带 Authorization 时不直接 401，交由上层判断
optional_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def _decode_username(token: str) -> str:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="登录状态已失效，请重新登录",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if "exp" not in payload:
            raise credentials_error
        username = payload.get("sub")
        if not username:
            raise credentials_error
        return username
    except JWTError:
        raise credentials_error


async def _load_user(username: str):
    """带缓存的用户加载。

    返回 CachedUser（id/username/is_superuser/tenant_id 只读投影），不是 ORM 实例。
    下游若需要可变字段（钱包余额等）必须自己查库，不要依赖这里的对象。
    """
    user = await get_user_cached(username)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录状态已失效，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用，请联系管理员",
        )
    return user


async def get_current_user(token: str = Depends(oauth2_scheme)):
    return await _load_user(_decode_username(token))


async def get_current_user_optional(token: str | None = Depends(optional_oauth2_scheme)):
    """可选鉴权：没带 token 或 token 失效时返回 None，而不是 401。

    用途：内容型读接口要对游客开放（否则 CDN 无法缓存 —— 带 Authorization 的响应
    CDN 默认不缓存，等于每个用户都回源）。用户态数据（是否已解锁等）必须走
    单独的接口，不能混在公共响应里。
    """
    if not token:
        return None
    try:
        return await _load_user(_decode_username(token))
    except HTTPException:
        return None


async def _validate_user(token: str):
    """按 token 解析用户，供内部服务或可选鉴权场景复用。"""
    return await _load_user(_decode_username(token))


async def get_current_user_ws(websocket: WebSocket, token: str | None = None) -> str | None:
    token = token or websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if "exp" not in payload:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return None
        username = payload.get("sub")
        if not username:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return None
        return username
    except JWTError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None
