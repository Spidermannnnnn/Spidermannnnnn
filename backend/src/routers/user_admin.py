"""超管用户管理：注册用户的列表 / 新建 / 编辑 / 启停 / 删除。

仅超级管理员（User.is_superuser=True）可访问；普通用户调用一律 403。
前缀：/api/v1/user（前端 baseURL 已含 /api/v1）。
"""
import re
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from src.core.auth import get_current_user
from src.core.security import get_password_hash
from src.core.user_cache import invalidate_user
from src.db.database import AsyncSessionLocal
from src.models.role import Role
from src.models.user import User
from src.models.user_role import UserRole
from src.models.wallet import Wallet

router = APIRouter(prefix="/user", tags=["用户管理"])

ADMIN_ROLE_NAME = "全局管理员"
NORMAL_ROLE_NAME = "普通用户"

USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{2,19}$")


def _require_superuser(user) -> None:
    if not getattr(user, "is_superuser", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅超级管理员可操作")


async def _get_role(db, role_key: str) -> Role:
    name = ADMIN_ROLE_NAME if role_key == "admin" else NORMAL_ROLE_NAME
    role = await db.scalar(select(Role).where(Role.name == name))
    if role is None:
        raise HTTPException(status_code=500, detail=f"角色「{name}」不存在，请先初始化角色")
    return role


async def _role_key_of(db, user_id: int) -> str:
    ur = await db.scalar(
        select(UserRole).join(Role, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    )
    if ur and ur.role_id:
        role = await db.get(Role, ur.role_id)
        if role and role.name == ADMIN_ROLE_NAME:
            return "admin"
    return "user"


def _serialize(u: User, role_key: str, role_name: str) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "nickname": getattr(u, "nickname", None),
        "role": role_key,
        "role_name": role_name,
        "is_superuser": bool(u.is_superuser),
        "is_active": bool(getattr(u, "is_active", True)),
        "created_at": u.created_at,
    }


# ---------------------------- Schemas ----------------------------

class UserCreateReq(BaseModel):
    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=8, max_length=64)
    nickname: Optional[str] = Field(None, max_length=64)
    role: str = Field("user", pattern="^(admin|user)$")


class UserUpdateReq(BaseModel):
    nickname: Optional[str] = Field(None, max_length=64)
    role: Optional[str] = Field(None, pattern="^(admin|user)$")
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=8, max_length=64)


# ---------------------------- 接口 ----------------------------

@router.get("/list")
async def list_users(
    page: int = 1,
    page_size: int = 10,
    keyword: Optional[str] = None,
    user=Depends(get_current_user),
):
    _require_superuser(user)
    page = max(1, page)
    page_size = min(50, max(1, page_size))

    async with AsyncSessionLocal() as db:
        q = select(User).order_by(User.id.desc())
        if keyword:
            kw = f"%{keyword.strip().lower()}%"
            q = q.where(func.lower(User.username).like(kw) | func.lower(func.coalesce(User.nickname, "")).like(kw))

        total = await db.scalar(select(func.count()).select_from(q.subquery()))
        rows = (await db.execute(q.offset((page - 1) * page_size).limit(page_size))).scalars().all()

        items = []
        for u in rows:
            rk = await _role_key_of(db, u.id)
            rn = ADMIN_ROLE_NAME if rk == "admin" else NORMAL_ROLE_NAME
            items.append(_serialize(u, rk, rn))

    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/{user_id}")
async def get_user(user_id: int, user=Depends(get_current_user)):
    _require_superuser(user)
    async with AsyncSessionLocal() as db:
        u = await db.get(User, user_id)
        if u is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        rk = await _role_key_of(db, u.id)
        rn = ADMIN_ROLE_NAME if rk == "admin" else NORMAL_ROLE_NAME
        return _serialize(u, rk, rn)


@router.post("")
async def create_user(req: UserCreateReq, user=Depends(get_current_user)):
    _require_superuser(user)
    username = req.username.strip().lower()
    if not USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="用户名需字母开头，含字母/数字/下划线，3-20 位")
    if any(c.isspace() for c in req.password) or not (any(c.isalpha() for c in req.password) and any(c.isdigit() for c in req.password)):
        raise HTTPException(status_code=400, detail="密码需 8-64 位，同时包含字母和数字，不含空格")

    async with AsyncSessionLocal() as db:
        exists = await db.scalar(select(User).where(func.lower(User.username) == username))
        if exists:
            raise HTTPException(status_code=409, detail="该用户名已被占用")

        role = await _get_role(db, req.role)
        is_super = req.role == "admin"
        new_user = User(
            username=username,
            password_hash=get_password_hash(req.password),
            nickname=req.nickname,
            is_superuser=is_super,
            is_active=True,
        )
        db.add(new_user)
        await db.flush()
        db.add(Wallet(tenant_id=int(getattr(new_user, "tenant_id", 0) or 0), user_id=new_user.id, balance=Decimal("0.00")))
        db.add(UserRole(user_id=new_user.id, role_id=role.id))
        await db.commit()
        await db.refresh(new_user)

    return {"id": new_user.id, "username": new_user.username, "role": req.role, "msg": "用户已创建"}


@router.put("/{user_id}")
async def update_user(user_id: int, req: UserUpdateReq, user=Depends(get_current_user)):
    _require_superuser(user)
    async with AsyncSessionLocal() as db:
        u = await db.get(User, user_id)
        if u is None:
            raise HTTPException(status_code=404, detail="用户不存在")

        # 禁止超管改动自己，避免把自己锁出后台
        if u.id == user.id:
            raise HTTPException(status_code=400, detail="不能修改当前登录的超管账号")

        if req.nickname is not None:
            u.nickname = req.nickname.strip() or None
        if req.is_active is not None:
            u.is_active = req.is_active
        if req.password:
            if any(c.isspace() for c in req.password) or not (any(c.isalpha() for c in req.password) and any(c.isdigit() for c in req.password)):
                raise HTTPException(status_code=400, detail="密码需 8-64 位，同时包含字母和数字，不含空格")
            u.password_hash = get_password_hash(req.password)
        if req.role is not None:
            role = await _get_role(db, req.role)
            u.is_superuser = req.role == "admin"
            # 重建角色绑定
            existing = (await db.execute(select(UserRole).where(UserRole.user_id == u.id))).scalars().all()
            for ur in existing:
                await db.delete(ur)
            db.add(UserRole(user_id=u.id, role_id=role.id))

        await db.commit()
        await db.refresh(u)
        await invalidate_user(u.username)
        rk = await _role_key_of(db, u.id)
        return _serialize(u, rk, ADMIN_ROLE_NAME if rk == "admin" else NORMAL_ROLE_NAME)


@router.delete("/{user_id}")
async def delete_user(user_id: int, user=Depends(get_current_user)):
    _require_superuser(user)
    async with AsyncSessionLocal() as db:
        u = await db.get(User, user_id)
        if u is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        if u.id == user.id:
            raise HTTPException(status_code=400, detail="不能删除当前登录的超管账号")

        # 级联清理：角色绑定 → 钱包 → 用户（流水记录保留作历史）
        urs = (await db.execute(select(UserRole).where(UserRole.user_id == u.id))).scalars().all()
        for ur in urs:
            await db.delete(ur)
        wallets = (await db.execute(select(Wallet).where(Wallet.user_id == u.id))).scalars().all()
        for w in wallets:
            await db.delete(w)
        await db.delete(u)
        await db.commit()
        await invalidate_user(u.username)

    return {"msg": "用户已删除"}
