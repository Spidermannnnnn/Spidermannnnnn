"""BranchEditor.vue 需要的互动剧本分支规则 CRUD。

基于 LiveInteractiveNode 模型，为前端提供 canvas_list / rules / rules/{id} REST 接口。
与 routers/branch.py（弹幕匹配/日志/黑名单）职责分离。
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.canvas import Canvas
from src.models.live_interactive import LiveInteractiveNode

router = APIRouter()


class RulePayload(BaseModel):
    canvas_id: int
    source_node_id: Optional[str] = None
    target_node_id: str
    keywords: list[str] = Field(default_factory=list)
    label: Optional[str] = None
    weight: int = 1


def _row_to_dict(r: LiveInteractiveNode) -> dict:
    return {
        "id": r.id,
        "canvas_id": r.canvas_id,
        "stream_id": r.stream_id,
        "source_node_id": r.source_node_id,
        "target_node_id": r.target_node_id,
        "keywords": r.keywords or [],
        "label": r.label,
        "weight": r.weight or 1,
        "created_at": r.created_at,
    }


@router.get("/branch/canvas_list")
async def canvas_list(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        tenant_id = getattr(user, "tenant_id", 0) or 0
        stmt = (
            select(Canvas)
            .where(Canvas.tenant_id == tenant_id, Canvas.user_id == user.id)
            .order_by(Canvas.id.desc())
            .limit(200)
        )
        rows = (await sess.execute(stmt)).scalars().all()
        return {"items": [{"id": c.id, "title": c.title} for c in rows]}


@router.get("/branch/rules")
async def list_rules(canvas_id: int = Query(...), user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        stmt = (
            select(LiveInteractiveNode)
            .where(LiveInteractiveNode.canvas_id == canvas_id)
            .order_by(LiveInteractiveNode.weight.asc(), LiveInteractiveNode.id.asc())
        )
        rows = (await sess.execute(stmt)).scalars().all()
        # 同一画布的所有镜头节点也一并返回，供前端 VueFlow 渲染
        canvas = await sess.get(Canvas, canvas_id)
        nodes, edges = [], []
        if canvas:
            import json as _json

            try:
                flow = _json.loads(canvas.flow_data or "{}")
                nodes = flow.get("nodes", [])
                edges = flow.get("edges", [])
            except (TypeError, ValueError):
                pass
        return {
            "rules": [_row_to_dict(r) for r in rows],
            "nodes": nodes,
            "edges": edges,
        }


@router.post("/branch/rules")
async def create_rule(payload: RulePayload, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        tenant_id = getattr(user, "tenant_id", 0) or 0
        rule = LiveInteractiveNode(
            canvas_id=payload.canvas_id,
            source_node_id=payload.source_node_id,
            target_node_id=payload.target_node_id,
            keywords=payload.keywords,
            label=payload.label,
            weight=payload.weight,
            tenant_id=tenant_id,
            user_id=user.id,
        )
        sess.add(rule)
        await sess.commit()
        await sess.refresh(rule)
        return _row_to_dict(rule)


@router.put("/branch/rules/{rule_id}")
async def update_rule(rule_id: int, payload: RulePayload, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        tenant_id = getattr(user, "tenant_id", 0) or 0
        rule = await sess.scalar(
            select(LiveInteractiveNode).where(
                LiveInteractiveNode.id == rule_id,
                LiveInteractiveNode.tenant_id == tenant_id,
            )
        )
        if not rule:
            raise HTTPException(status_code=404, detail="规则不存在")
        rule.canvas_id = payload.canvas_id
        rule.source_node_id = payload.source_node_id
        rule.target_node_id = payload.target_node_id
        rule.keywords = payload.keywords
        rule.label = payload.label
        rule.weight = payload.weight
        await sess.commit()
        await sess.refresh(rule)
        return _row_to_dict(rule)


@router.delete("/branch/rules/{rule_id}")
async def delete_rule(rule_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        tenant_id = getattr(user, "tenant_id", 0) or 0
        rule = await sess.scalar(
            select(LiveInteractiveNode).where(
                LiveInteractiveNode.id == rule_id,
                LiveInteractiveNode.tenant_id == tenant_id,
            )
        )
        if not rule:
            raise HTTPException(status_code=404, detail="规则不存在")
        await sess.delete(rule)
        await sess.commit()
        return {"ok": True}
