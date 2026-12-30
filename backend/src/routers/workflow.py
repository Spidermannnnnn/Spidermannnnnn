"""工作流模板化 + 批量出片路由（P0-2）。

能力边界：
  模板：从画布另存 / 直接新建，节点骨架 + 全局默认参数；实例化为新画布。
  批量：基于模板把每组素材替换进镜头槽位，批量创建 ProdShot 并逐条入队渲染。

镜头的额度预扣、通道解析、Celery 入队全部复用 production 路由的 `_enqueue`，
不在本模块重复实现计费与 provider 解析，避免两套口径漂移。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from src.core.auth import get_current_user
from src.core.billing import tenant_of
from src.core.webhook import dispatch as webhook_dispatch
from src.db.database import AsyncSessionLocal
from src.models.canvas import Canvas
from src.models.drama import Drama
from src.models.production import ProdAsset, ProdShot
from src.models.workflow import WorkflowBatch, WorkflowTemplate
from src.routers.production import RenderIn, _enqueue

router = APIRouter(prefix="/api/v1/workflow", tags=["工作流模板与批量出片"])


# ---------- schemas ----------
class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    category: str = ""
    nodes: list[dict] = Field(default_factory=list)
    edges: list[dict] = Field(default_factory=list)
    config: dict = Field(default_factory=dict)
    meta: dict = Field(default_factory=dict)
    cross_drama: bool = True
    # 从现有画布快照另存为模板（与 nodes/edges 同时传时以画布为准）
    from_canvas_id: int | None = None


class TemplatePatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    description: str | None = None
    category: str | None = None
    nodes: list[dict] | None = None
    edges: list[dict] | None = None
    config: dict | None = None
    meta: dict | None = None
    cross_drama: bool | None = None


class InstantiateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    drama_id: int | None = None


class Replacement(BaseModel):
    character_ids: list[int] = Field(default_factory=list)
    scene_id: int | None = None
    voice_id: str | None = None
    note: str = ""


class BatchIn(BaseModel):
    template_id: int
    drama_id: int
    episode: int = 1
    name: str = Field(min_length=1, max_length=200)
    replacements: list[Replacement] = Field(default_factory=list)
    quality: str = "draft"
    provider: str = "auto"
    model_id: str | None = None


# ---------- helpers ----------
def _node_packet(node: dict) -> dict:
    """把画布节点（data/config 嵌套）归一化成镜头字段，便于模板复用。"""
    data = node.get("data") or {}
    cfg = data.get("config") or {}
    return {
        "title": data.get("label") or node.get("title") or "镜头",
        "prompt": cfg.get("prompt") or node.get("prompt") or data.get("prompt") or "",
        "dialogue": cfg.get("dialogue") or node.get("dialogue") or data.get("dialogue") or "",
        "voice_id": cfg.get("voice_id") or node.get("voice_id"),
        "duration_sec": cfg.get("duration_sec") or node.get("duration_sec") or data.get("duration") or 5.0,
        "aspect": cfg.get("aspect") or node.get("aspect") or "9:16",
        "character_ids": cfg.get("character_ids") or node.get("character_ids") or [],
        "scene_id": cfg.get("scene_id") or node.get("scene_id"),
    }


def _template_dict(t: WorkflowTemplate) -> dict:
    return {
        "id": t.id, "tenant_id": t.tenant_id, "user_id": t.user_id,
        "name": t.name, "description": t.description, "category": t.category,
        "nodes": t.nodes or [], "edges": t.edges or [], "config": t.config or {},
        "meta": t.meta or {}, "is_system": bool(t.is_system),
        "cross_drama": bool(t.cross_drama),
        "created_at": str(t.created_at), "updated_at": str(t.updated_at),
    }


def _batch_dict(b: WorkflowBatch) -> dict:
    return {
        "id": b.id, "tenant_id": b.tenant_id, "user_id": b.user_id,
        "template_id": b.template_id, "drama_id": b.drama_id, "name": b.name,
        "status": b.status, "replacements": b.replacements or [],
        "shots": b.shots or [], "total": b.total, "done": b.done, "failed": b.failed,
        "error": b.error or "", "created_at": str(b.created_at),
        "finished_at": str(b.finished_at) if b.finished_at else None,
    }


async def _load_template(sess, template_id: int, tenant_id: int) -> WorkflowTemplate:
    t = await sess.get(WorkflowTemplate, template_id)
    if not t or int(t.tenant_id) != int(tenant_id):
        raise HTTPException(status_code=404, detail="模板不存在")
    return t


async def _asset_rows(sess, tenant_id, drama_id, character_ids, scene_id):
    """解析模板/替换组引用的角色与场景，标注是否可用于目标剧目。

    可用规则：资产属于目标剧目，或资产已开放跨剧目复用（cross_drama=True）。
    返回 (available, rejected)：
      available: [{asset_id, kind, name, drama_id, cross_drama}]
      rejected:  [{asset_id, kind, name, reason}]
    """
    ids = [int(x) for x in (character_ids or [])]
    if scene_id:
        ids.append(int(scene_id))
    available: list[dict] = []
    rejected: list[dict] = []
    if not ids:
        return available, rejected
    res = await sess.execute(
        select(ProdAsset).where(ProdAsset.tenant_id == tenant_id, ProdAsset.id.in_(ids)))
    found = {a.id: a for a in res.scalars().all()}
    for aid in ids:
        a = found.get(aid)
        if not a:
            rejected.append({"asset_id": aid, "kind": "", "name": "",
                             "reason": "资产不存在或不属于本租户"})
            continue
        row = {"asset_id": a.id, "kind": a.kind, "name": a.name,
               "drama_id": a.drama_id, "cross_drama": bool(a.cross_drama)}
        usable = (a.drama_id == drama_id) or bool(a.cross_drama)
        if usable:
            available.append(row)
        else:
            rejected.append({**row, "reason": "未开放跨剧目复用，且不属于当前剧目"})
    return available, rejected


@router.post("/templates/{template_id}/assets")
async def preview_template_assets(template_id: int, drama_id: int | None = None,
                                  user=Depends(get_current_user)):
    """解析模板节点引用的角色/场景素材，预览跨剧目可用性（不落库、不入队）。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        t = await _load_template(sess, template_id, tenant_id)
        chars: list[int] = []
        scene = None
        for node in t.nodes or []:
            pkt = _node_packet(node)
            chars += [int(x) for x in (pkt["character_ids"] or [])]
            scene = scene or pkt["scene_id"]
        available, rejected = await _asset_rows(sess, tenant_id, drama_id, chars, scene)
        return {"template_id": t.id, "cross_drama": bool(t.cross_drama),
                "target_drama_id": drama_id, "available": available, "rejected": rejected}


# ---------- 模板 CRUD ----------
@router.get("/templates")
async def list_templates(
    category: str | None = None,
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    user=Depends(get_current_user),
):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        stmt = select(WorkflowTemplate).where(WorkflowTemplate.tenant_id == tenant_id)
        if category:
            stmt = stmt.where(WorkflowTemplate.category == category)
        if keyword:
            stmt = stmt.where(WorkflowTemplate.name.ilike(f"%{keyword}%"))
        total = await sess.scalar(select(func.count()).select_from(stmt.subquery()))
        res = await sess.execute(stmt.order_by(desc(WorkflowTemplate.id)).offset((page - 1) * size).limit(size))
        return {"list": [_template_dict(t) for t in res.scalars().all()],
                "total": total, "page": page, "size": size}


@router.post("/templates")
async def create_template(payload: TemplateIn, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    nodes, edges = payload.nodes, payload.edges
    async with AsyncSessionLocal() as sess:
        if payload.from_canvas_id is not None:
            canvas = await sess.get(Canvas, payload.from_canvas_id)
            if not canvas or int(canvas.tenant_id) != int(tenant_id):
                raise HTTPException(status_code=404, detail="画布不存在，无法另存为模板")
            try:
                nodes = json.loads(canvas.nodes) if canvas.nodes else []
                edges = json.loads(canvas.edges) if canvas.edges else []
            except (TypeError, ValueError):
                nodes, edges = [], []
        t = WorkflowTemplate(
            tenant_id=tenant_id, user_id=user.id, name=payload.name,
            description=payload.description, category=payload.category,
            nodes=nodes, edges=edges, config=payload.config, meta=payload.meta,
            cross_drama=payload.cross_drama,
        )
        sess.add(t)
        await sess.commit()
        await sess.refresh(t)
        return _template_dict(t)


@router.get("/templates/{template_id}")
async def get_template(template_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        return _template_dict(await _load_template(sess, template_id, tenant_id))


@router.put("/templates/{template_id}")
async def update_template(template_id: int, payload: TemplatePatch, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        t = await _load_template(sess, template_id, tenant_id)
        if t.is_system:
            raise HTTPException(status_code=403, detail="系统预置模板不可修改")
        for k, v in payload.model_dump(exclude_unset=True).items():
            setattr(t, k, v)
        await sess.commit()
        await sess.refresh(t)
        return _template_dict(t)


@router.delete("/templates/{template_id}")
async def delete_template(template_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        t = await _load_template(sess, template_id, tenant_id)
        if t.is_system:
            raise HTTPException(status_code=403, detail="系统预置模板不可删除")
        await sess.delete(t)
        await sess.commit()
        return {"ok": True}


@router.post("/templates/{template_id}/instantiate")
async def instantiate_template(template_id: int, payload: InstantiateIn, user=Depends(get_current_user)):
    """把模板复制成一张新画布（保留节点/连线骨架），可挂到指定剧目。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        t = await _load_template(sess, template_id, tenant_id)
        if payload.drama_id is not None:
            drama = await sess.get(Drama, payload.drama_id)
            if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
                raise HTTPException(status_code=404, detail="剧目不存在")
        flow = {"nodes": t.nodes or [], "edges": t.edges or []}
        canvas = Canvas(
            title=payload.title, content="",
            flow_data=json.dumps(flow, ensure_ascii=False),
            tenant_id=tenant_id, user_id=user.id,
        )
        sess.add(canvas)
        await sess.commit()
        await sess.refresh(canvas)
        return {"canvas_id": canvas.id, "nodes": len(flow["nodes"]), "edges": len(flow["edges"])}


# ---------- 批量出片 ----------
@router.post("/batches")
async def create_batch(payload: BatchIn, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, payload.drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        tpl = await _load_template(sess, payload.template_id, tenant_id)

        nodes = tpl.nodes or []
        if not nodes:
            raise HTTPException(status_code=400, detail="模板没有镜头节点，无法批量出片")

        repl = [r.model_dump() for r in payload.replacements]
        # 替换组不足时按空组兜底；超出部分忽略
        defaults = tpl.config or {}

        batch = WorkflowBatch(
            tenant_id=tenant_id, user_id=user.id, template_id=tpl.id, drama_id=payload.drama_id,
            name=payload.name, status=WorkflowBatch.STATUS_RUNNING, replacements=repl,
            shots=[], total=0, done=0, failed=0,
        )
        sess.add(batch)
        await sess.commit()
        await sess.refresh(batch)

    shot_rows: list[dict] = []
    done = failed = 0
    # 逐条创建镜头并复用 production 入队（额度/通道/任务调度统一口径）
    async with AsyncSessionLocal() as sess:
        for idx, node in enumerate(nodes):
            pkt = _node_packet(node)
            rep = repl[idx] if idx < len(repl) else {}
            character_ids = rep.get("character_ids") or pkt["character_ids"]
            scene_id = rep.get("scene_id") or pkt["scene_id"]
            voice_id = rep.get("voice_id") or pkt["voice_id"]
            duration_sec = float(pkt["duration_sec"] or defaults.get("duration_sec", 5.0))
            aspect = pkt["aspect"] or defaults.get("aspect", "9:16")

            # 跨剧目复用校验：仅保留属于本剧或已开放复用的资产，不可用项剔除并留痕
            available, rejected = await _asset_rows(
                sess, tenant_id, payload.drama_id, character_ids, scene_id)
            usable_ids = {r["asset_id"] for r in available}
            usable_chars = [int(c) for c in character_ids if int(c) in usable_ids]
            usable_scene = scene_id if (scene_id and int(scene_id) in usable_ids) else None

            seq = idx + 1
            shot = ProdShot(
                tenant_id=tenant_id, drama_id=payload.drama_id, episode=payload.episode,
                seq=seq, title=pkt["title"], prompt=pkt["prompt"], dialogue=pkt["dialogue"],
                voice_id=voice_id, duration_sec=duration_sec, aspect=aspect,
                character_ids=usable_chars, scene_id=usable_scene,
                provider=payload.provider, model_id=payload.model_id, quality=payload.quality,
            )
            sess.add(shot)
            await sess.commit()
            await sess.refresh(shot)

            try:
                await _enqueue(
                    shot.id,
                    RenderIn(quality=payload.quality, provider=payload.provider, model_id=payload.model_id),
                    user, rerender=False,
                )
                status = "queued"
                done += 1
            except HTTPException as exc:
                status = "failed"
                failed += 1
                shot.last_error = str(exc.detail)
                await sess.commit()
            shot_rows.append({
                "shot_id": shot.id, "seq": seq, "title": pkt["title"],
                "character_ids": usable_chars, "scene_id": usable_scene,
                "rejected_assets": rejected, "status": status,
            })

        batch.total = len(nodes)
        batch.done = done
        batch.failed = failed
        batch.shots = shot_rows
        if failed == 0:
            batch.status = WorkflowBatch.STATUS_DONE
        elif done == 0:
            batch.status = WorkflowBatch.STATUS_FAILED
        else:
            batch.status = WorkflowBatch.STATUS_PARTIAL
        batch.finished_at = datetime.utcnow()
        await sess.commit()
        await sess.refresh(batch)
        await webhook_dispatch(batch.tenant_id, "batch.done", {
            "batch_id": batch.id, "drama_id": batch.drama_id, "name": batch.name,
            "status": batch.status, "total": batch.total, "done": batch.done,
            "failed": batch.failed, "shots": batch.shots or [],
        })
        return _batch_dict(batch)


@router.get("/batches")
async def list_batches(
    drama_id: int | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    user=Depends(get_current_user),
):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        stmt = select(WorkflowBatch).where(WorkflowBatch.tenant_id == tenant_id)
        if drama_id is not None:
            stmt = stmt.where(WorkflowBatch.drama_id == drama_id)
        total = await sess.scalar(select(func.count()).select_from(stmt.subquery()))
        res = await sess.execute(stmt.order_by(desc(WorkflowBatch.id)).offset((page - 1) * size).limit(size))
        return {"list": [_batch_dict(b) for b in res.scalars().all()],
                "total": total, "page": page, "size": size}


@router.get("/batches/{batch_id}")
async def get_batch(batch_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        b = await sess.get(WorkflowBatch, batch_id)
        if not b or int(b.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="批次不存在")
        return _batch_dict(b)


@router.post("/batches/{batch_id}/rerun")
async def rerun_batch(batch_id: int, user=Depends(get_current_user)):
    """重跑批次中失败/未出片的镜头。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        b = await sess.get(WorkflowBatch, batch_id)
        if not b or int(b.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="批次不存在")
        pending = [s for s in (b.shots or []) if s.get("status") in {"failed", "draft", "queued"}]
        if not pending:
            raise HTTPException(status_code=400, detail="没有需要重跑的镜头")

        done = failed = 0
        rows = list(b.shots or [])
        for row in pending:
            shot = await sess.get(ProdShot, row["shot_id"])
            if not shot or int(shot.tenant_id) != int(tenant_id):
                continue
            try:
                await _enqueue(
                    shot.id,
                    RenderIn(quality=shot.quality, provider=shot.provider, model_id=shot.model_id),
                    user, rerender=False,
                )
                row["status"] = "queued"
                done += 1
            except HTTPException as exc:
                row["status"] = "failed"
                shot.last_error = str(exc.detail)
                await sess.commit()
                failed += 1
        b.done = done
        b.failed = failed
        b.shots = rows
        b.status = WorkflowBatch.STATUS_DONE if failed == 0 else WorkflowBatch.STATUS_PARTIAL
        b.finished_at = datetime.utcnow()
        await sess.commit()
        await sess.refresh(b)
        await webhook_dispatch(b.tenant_id, "batch.done", {
            "batch_id": b.id, "drama_id": b.drama_id, "name": b.name,
            "status": b.status, "total": b.total, "done": b.done,
            "failed": b.failed, "shots": b.shots or [], "rerun": True,
        })
        return _batch_dict(b)
