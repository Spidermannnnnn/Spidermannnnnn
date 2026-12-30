from datetime import datetime, timedelta
from src.models.tenant import Tenant
from src.models.subscription import UserSubscription
from decimal import Decimal
import logging
import re
import secrets
import smtplib
import ssl
import threading
from email.header import Header
from email.mime.text import MIMEText

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select

from src.config import settings
from src.core.auth import get_current_user
from src.core.security import create_access_token, get_password_hash, verify_password
from src.db.database import AsyncSessionLocal
from pydantic import BaseModel, Field, field_validator
from src.models.role import Role
from src.models.user import User
from src.models.user_role import UserRole
from src.models.wallet import Wallet

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])

LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 300

# 自助注册禁止占用的系统/保留用户名（小写精确匹配）
RESERVED_USERNAMES = {
    "admin", "administrator", "root", "superuser", "system", "sysop",
    "saas", "api", "docs", "www", "mail", "email", "support", "help",
    "service", "staff", "moderator", "operator", "drama", "default",
    "anonymous", "guest", "test", "demo",
}

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


async def _login_rate_limited(key: str) -> bool:
    """基于 Redis 的登录失败限流；Redis 不可用时放行并记录告警。"""
    try:
        client = aioredis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=1,
        )
        try:
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, LOGIN_WINDOW_SECONDS)
        finally:
            await client.aclose()
        return count > LOGIN_MAX_ATTEMPTS
    except Exception as exc:  # noqa: BLE001
        logger.warning("登录限流不可用，已跳过: %s", exc)
        return False


async def _clear_login_attempts(key: str) -> None:
    try:
        client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
        try:
            await client.delete(key)
        finally:
            await client.aclose()
    except Exception:  # noqa: BLE001
        pass


@router.post("/login")
async def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends()):
    if not form_data.username or not form_data.password:
        raise HTTPException(
            status_code=400,
            detail="请以表单格式提交（application/x-www-form-urlencoded），字段名 username / password",
        )
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"auth:login:{client_ip}:{form_data.username}"
    if await _login_rate_limited(rate_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="尝试次数过多，请稍后再试",
        )

    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(User).where(User.username == form_data.username))
        user = res.scalar_one_or_none()

    if user is None or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用，请联系管理员",
        )

    await _clear_login_attempts(rate_key)
    token = create_access_token({"sub": user.username})
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": user.username,
        "is_superuser": bool(user.is_superuser),
    }


@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "is_superuser": bool(user.is_superuser),
    }

# ============================================================
# 观众端注册
# ============================================================

REGISTER_MAX_PER_HOUR = 10
REGISTER_WINDOW_SECONDS = 3600


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=8, max_length=64)
    contact: str | None = None
    code: str | None = None

    @field_validator("username")
    @classmethod
    def _check_username(cls, v: str) -> str:
        v = v.strip()
        if not v.isascii():
            raise ValueError("用户名只能用字母、数字、下划线")
        if not all(c.isalnum() or c == "_" for c in v):
            raise ValueError("用户名只能用字母、数字、下划线")
        if not v[0].isalpha():
            raise ValueError("用户名必须以字母开头")
        return v

    @field_validator("password")
    @classmethod
    def _check_password(cls, v: str) -> str:
        if any(c.isspace() for c in v):
            raise ValueError("密码不能包含空格")
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("密码必须同时包含字母和数字")
        return v


def _new_redis():
    return aioredis.from_url(
        settings.REDIS_URL, decode_responses=True, socket_connect_timeout=1, socket_timeout=1
    )


async def _register_rate_limited(key: str) -> bool:
    """注册限流（同 IP 每小时 N 次）；Redis 不可用时放行。"""
    try:
        client = _new_redis()
        try:
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, REGISTER_WINDOW_SECONDS)
        finally:
            await client.aclose()
        return count > REGISTER_MAX_PER_HOUR
    except Exception as exc:  # noqa: BLE001
        logger.warning("注册限流不可用，已跳过: %s", exc)
        return False


# ------------------------------------------------------------
# 验证码（邮箱 / 短信）；未配置真实渠道时走开发桩
# ------------------------------------------------------------

def _normalize_contact(v: str) -> str:
    v = (v or "").strip()
    if EMAIL_RE.match(v):
        return v.lower()
    return v


def _is_contact(v: str) -> bool:
    return bool(EMAIL_RE.match(v) or PHONE_RE.match(v))


async def _save_code(contact: str, code: str) -> None:
    client = _new_redis()
    try:
        await client.setex(f"auth:code:register:{contact}", settings.REGISTER_CODE_TTL, code)
    finally:
        await client.aclose()


async def _peek_code(contact: str) -> str | None:
    client = _new_redis()
    try:
        return await client.get(f"auth:code:register:{contact}")
    finally:
        await client.aclose()


async def _clear_code(contact: str) -> None:
    client = _new_redis()
    try:
        await client.delete(f"auth:code:register:{contact}")
    finally:
        await client.aclose()


async def _resend_blocked(contact: str) -> bool:
    """同一联系方式重发间隔限流；Redis 不可用时放行。"""
    try:
        client = _new_redis()
        try:
            key = f"auth:code:resend:{contact}"
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, settings.REGISTER_CODE_RESEND_INTERVAL)
        finally:
            await client.aclose()
        return count > 1
    except Exception as exc:  # noqa: BLE001
        logger.warning("验证码重发限流不可用，已跳过: %s", exc)
        return False


def _smtp_send(to_addr: str, code: str) -> None:
    """同步 SMTP 发信，由调用方放入后台线程，避免阻塞事件循环。"""
    msg = MIMEText(
        f"您的注册验证码为 {code}，{settings.REGISTER_CODE_TTL // 60} 分钟内有效。",
        "plain",
        "utf-8",
    )
    msg["Subject"] = Header("注册验证码", "utf-8")
    msg["From"] = settings.MAIL_FROM or settings.MAIL_SMTP_USER
    msg["To"] = to_addr
    context = ssl.create_default_context()
    if settings.MAIL_SMTP_SSL:
        server = smtplib.SMTP_SSL(
            settings.MAIL_SMTP_HOST, settings.MAIL_SMTP_PORT, context=context, timeout=10
        )
    else:
        server = smtplib.SMTP(settings.MAIL_SMTP_HOST, settings.MAIL_SMTP_PORT, timeout=10)
    try:
        server.login(settings.MAIL_SMTP_USER, settings.MAIL_SMTP_PASSWORD)
        server.sendmail(msg["From"], [to_addr], msg.as_string())
    finally:
        server.quit()


def _deliver_code(contact: str, code: str) -> None:
    """按联系方式选渠道；未配置真实渠道时记录日志走开发桩。"""
    if EMAIL_RE.match(contact):
        if settings.MAIL_SMTP_HOST and settings.MAIL_SMTP_USER:
            threading.Thread(target=_smtp_send, args=(contact, code), daemon=True).start()
        else:
            logger.warning("SMTP 未配置，开发桩邮件验证码 contact=%s code=%s", contact, code)
    else:
        logger.warning("短信渠道未接入，开发桩短信验证码 contact=%s code=%s", contact, code)


@router.get("/register-config")
async def register_config():
    """注册页前端配置：是否强制验证码、验证码有效期与重发间隔。"""
    return {
        "captcha_enabled": settings.REGISTER_CAPTCHA_ENABLED,
        "code_ttl": settings.REGISTER_CODE_TTL,
        "resend_interval": settings.REGISTER_CODE_RESEND_INTERVAL,
    }


class SendCodeIn(BaseModel):
    contact: str
    scene: str = "register"


@router.post("/send-code")
async def send_code(data: SendCodeIn, request: Request):
    """发送注册验证码。未配置真实邮件/短信渠道时走开发桩，非生产环境随响应回传 dev_code。"""
    contact = _normalize_contact(data.contact)
    if not _is_contact(contact):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="联系方式格式不正确")

    if await _resend_blocked(contact):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="验证码发送过于频繁，请稍后再试"
        )

    code = f"{secrets.randbelow(10 ** settings.REGISTER_CODE_LENGTH):0{settings.REGISTER_CODE_LENGTH}d}"
    await _save_code(contact, code)
    _deliver_code(contact, code)

    resp: dict = {"msg": "验证码已发送"}
    # 开发桩：生产环境或已配置真实邮件渠道时不回传验证码
    if not settings.is_production and not (EMAIL_RE.match(contact) and settings.MAIL_SMTP_HOST):
        resp["dev_code"] = code
    return resp


@router.post("/register")
async def register(data: RegisterIn, request: Request):
    """观众端自助注册：建用户 + 建钱包（余额 0）+ 绑定普通用户角色，成功后直接返回 token。"""
    client_ip = request.client.host if request.client else "unknown"
    if await _register_rate_limited(f"auth:register:{client_ip}"):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="注册过于频繁，请稍后再试")

    username = data.username.strip().lower()
    if username in RESERVED_USERNAMES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该用户名不可用，请更换")

    contact = _normalize_contact(data.contact or "")
    if settings.REGISTER_CAPTCHA_ENABLED:
        if not _is_contact(contact):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请填写正确的邮箱或手机号")
        saved = await _peek_code(contact)
        if not saved or not data.code or not secrets.compare_digest(saved, data.code.strip()):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="验证码错误或已过期")
        await _clear_code(contact)
    else:
        contact = None  # 关闭验证码强校验时不落联系方式

    async with AsyncSessionLocal() as sess:
        exists = await sess.scalar(select(User).where(func.lower(User.username) == username))
        if exists:
            raise HTTPException(status_code=409, detail="该用户名已被占用")

        # 先建租户, 再挂用户/钱包/套餐: 租户口径必须一次落定, 不能靠 getattr(...,0) 兜底
        tenant = Tenant(name=f"{username}租户")
        sess.add(tenant)
        await sess.flush()  # 拿到 tenant.id

        user = User(username=username, password_hash=get_password_hash(data.password),
                    tenant_id=tenant.id, is_superuser=False)
        sess.add(user)
        await sess.flush()  # 拿到 user.id

        sess.add(Wallet(tenant_id=tenant.id, user_id=user.id, balance=Decimal("0.00")))
        # 口径对齐存量两条: plan 1 = 渲染10分钟/存储5GB/云端0秒, 30天到期
        sess.add(UserSubscription(tenant_id=tenant.id, plan_id=1,
                                  remaining_render_minutes=10.0,
                                  remaining_cloud_seconds=0.0,
                                  remaining_storage_gb=5.0,
                                  expire_at=datetime.utcnow() + timedelta(days=30)))

        normal_role = await sess.scalar(select(Role).where(Role.name == "普通用户"))
        if normal_role:
            sess.add(UserRole(user_id=user.id, role_id=normal_role.id))

        await sess.commit()
        await sess.refresh(user)
        user_id = user.id

    token = create_access_token({"sub": username})
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": username,
        "user_id": user_id,
        "is_superuser": False,
        "msg": "注册成功",
    }
