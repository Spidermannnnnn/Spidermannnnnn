# -*- coding: utf-8 -*-
"""画布团队成员协同：登录成员的持续授权（区别于只读外链分享码）。

角色：owner 可管理 / editor 可编辑 / viewer 仅查看。
本层只解决「谁能进、能改什么」；实时光标与 OT 合并不在此层。
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.core.auth import get_current_user
from src.core.billing import tenant_of
from src.db.database import AsyncSessionLocal
from src.models.canvas import Canvas
from src.models.canvas_member import CanvasMember

router = APIRouter(tags=["canvas-member"])

ROLES = {"owner", "editor", "viewer"}
WRITE_ROLES = {"owner", "editor"}


class MemberIn(BaseModel):
    user_id: int
    role: str = Field(default="viewer")


class MemberRolePatch(BaseModel):
    role: str


async def _load_canvas(sess, canvas_id: int, tenant_id: int) -> Canvas:
    c = await sess.get(Canvas, canvas_id)
    if not c:
        raise HTTPException(404, "画布不存在")
    if c.tenant_id is not None and int(c.tenant_id) != int(tenant_id):
        raise HTTPException(404, "画布不存在")
    return c


async def _get_member(sess, canvas_id: int, user_id: int) -> CanvasMember | None:
    return (await sess.execute(
        select(CanvasMember).where(CanvasMember.canvas_id == canvas_id,
                                   CanvasMember.user_id == user_id)
    )).scalar_one_or_none()


def _ensure_write(member: CanvasMember | None) -> None:
    if not member or member.role not in WRITE_ROLES:
        raise HTTPException(403, "仅负责人或编辑可管理成员")


@router.get("/{canvas_id}/members")
async def list_members(canvas_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        await _load_canvas(sess, canvas_id, tenant_id)
        me = await _get_member(sess, canvas_id, user.id)
        # 建画布人默认视为 owner；未登记成员不可见
        if not me:
            raise HTTPException(403, "你不是该画布成员")
        rows = (await sess.execute(
            select(CanvasMember).where(CanvasMember.canvas_id == canvas_id)
        )).scalars().all()
        return {"members": [
            {"user_id": m.user_id, "role": m.role, "invited_by": m.invited_by,
             "created_at": m.created_at} for m in rows
        ]}


@router.post("/{canvas_id}/members")
async def add_member(canvas_id: int, payload: MemberIn, user=Depends(get_current_user)):
    if payload.role not in ROLES:
        raise HTTPException(400, f"role 必须是 {sorted(ROLES)}")
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        await _load_canvas(sess, canvas_id, tenant_id)
        me = await _get_member(sess, canvas_id, user.id)
        _ensure_write(me)
        if payload.user_id == user.id:
            raise HTTPException(400, "不能把自己重复加入")
        existing = await _get_member(sess, canvas_id, payload.user_id)
        if existing:
            existing.role = payload.role
            existing.invited_by = user.id
        else:
            sess.add(CanvasMember(canvas_id=canvas_id, user_id=payload.user_id,
                                  role=payload.role, invited_by=user.id))
        await sess.commit()
    return {"ok": True, "user_id": payload.user_id, "role": payload.role}


@router.patch("/{canvas_id}/members/{target_user_id}")
async def patch_member(canvas_id: int, target_user_id: int, payload: MemberRolePatch,
                       user=Depends(get_current_user)):
    if payload.role not in ROLES:
        raise HTTPException(400, f"role 必须是 {sorted(ROLES)}")
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        await _load_canvas(sess, canvas_id, tenant_id)
        me = await _get_member(sess, canvas_id, user.id)
        _ensure_write(me)
        target = await _get_member(sess, canvas_id, target_user_id)
        if not target:
            raise HTTPException(404, "成员不存在")
        if target.role == "owner" and payload.role != "owner":
            raise HTTPException(400, "负责人角色不可被降级")
        target.role = payload.role
        await sess.commit()
    return {"ok": True, "user_id": target_user_id, "role": payload.role}


@router.delete("/{canvas_id}/members/{target_user_id}")
async def remove_member(canvas_id: int, target_user_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        await _load_canvas(sess, canvas_id, tenant_id)
        me = await _get_member(sess, canvas_id, user.id)
        _ensure_write(me)
        target = await _get_member(sess, canvas_id, target_user_id)
        if not target:
            raise HTTPException(404, "成员不存在")
        if target.role == "owner":
            raise HTTPException(400, "负责人不可被移除")
        await sess.delete(target)
        await sess.commit()
    return {"ok": True, "removed": target_user_id}
