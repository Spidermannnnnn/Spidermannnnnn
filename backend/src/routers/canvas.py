from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.database import AsyncSessionLocal
from src.models.canvas import Canvas
from src.models.canvas_snapshot import CanvasSnapshot
from src.models.canvas_share import CanvasShare
from src.models.render_task import RenderTask
from src.schemas.canvas import CanvasCreate, CanvasOut, CanvasSavePayload
from src.schemas.canvas_ext import SnapshotCreate, SnapshotOut, ShareCreate, ShareOut, RenderSubmitPayload
from src.core.auth import get_current_user
from src.core.sensitive_filter import replace_sensitive, sanitize_data
from typing import Optional, Dict, Any
import json
import uuid
from datetime import datetime, timedelta

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

def validate_timeline_nodes(nodes: list, edges: list) -> tuple[bool, list]:
    errors = []
    node_ids = set()
    for n in nodes:
        nid = n.get("id")
        if not nid:
            errors.append("节点缺少id")
        if nid in node_ids:
            errors.append(f"重复节点ID {nid}")
        node_ids.add(nid)
        data = n.get("data", {})
        dur = data.get("duration")
        if not isinstance(dur, (int, float)) or dur <= 0:
            errors.append(f"节点【{data.get('label','unnamed')}】时长必须大于0")
        cat = data.get("category")
        cfg = data.get("config", {})
        if cat == "material":
            if not cfg.get("materialId"):
                errors.append(f"素材节点【{data.get('label')}】未选择素材ID")
        elif cat == "avatar":
            if not cfg.get("avatarId"):
                errors.append(f"数字人节点【{data.get('label')}】未选择数字人ID")
            if not cfg.get("script"):
                errors.append(f"数字人节点【{data.get('label')}】缺少台词")
        elif cat == "subtitle":
            if not cfg.get("text"):
                errors.append(f"字幕节点【{data.get('label')}】字幕内容为空")
        elif cat == "transition":
            if not cfg.get("transitionType"):
                errors.append(f"转场节点【{data.get('label')}】缺少转场类型")
    for e in edges:
        s = e.get("source")
        t = e.get("target")
        if s not in node_ids or t not in node_ids:
            errors.append(f"连线 {s} → {t} 节点不存在")
        if s == t:
            errors.append(f"连线 {s} → {t} 不能自连")
    return len(errors) == 0, errors

@router.get("", response_model=dict)
async def list_canvas(
    tenant_id: int | None = None,
    user_id: int | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    tenant_id = tenant_id if tenant_id is not None else getattr(user, "tenant_id", 0)
    user_id = user_id if user_id is not None else user.id
    stmt = select(Canvas).where(
        Canvas.tenant_id == tenant_id,
        Canvas.user_id == user_id
    ).order_by(desc(Canvas.id))
    total_stmt = select(Canvas).where(
        Canvas.tenant_id == tenant_id,
        Canvas.user_id == user_id
    )
    res = await db.execute(stmt.offset((page - 1) * size).limit(size))
    total_res = await db.execute(total_stmt)
    items = [
        {
            "id": c.id,
            "title": c.title,
            "content": c.content,
            "flow_data": c.flow_data,
            "tenant_id": c.tenant_id,
            "user_id": c.user_id,
            "created_at": c.created_at,
        }
        for c in res.scalars().all()
    ]
    total = len(total_res.scalars().all())
    return {"list": items, "total": total, "page": page, "size": size}

@router.get("/{canvas_id}", response_model=CanvasOut)
async def get_canvas_detail(
    canvas_id: int,
    tenant_id: int | None = None,
    user_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    tenant_id = tenant_id if tenant_id is not None else getattr(user, "tenant_id", 0)
    user_id = user_id if user_id is not None else user.id
    stmt = select(Canvas).where(
        Canvas.id == canvas_id,
        Canvas.tenant_id == tenant_id,
        Canvas.user_id == user_id
    )
    canvas = await db.scalar(stmt)
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    return canvas

@router.post("", response_model=CanvasOut)
async def create_canvas(
    data: CanvasCreate,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    obj = Canvas(
        title=await replace_sensitive(data.title),
        content=data.content,
        tenant_id=getattr(user, "tenant_id", 0),
        user_id=user.id,
        flow_data=json.dumps({"nodes": [], "edges": []}, ensure_ascii=False),
    )
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj

@router.put("/{canvas_id}/save", response_model=CanvasOut)
async def save_canvas_graph(
    canvas_id: int,
    payload: CanvasSavePayload,
    tenant_id: int | None = None,
    user_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    tenant_id = tenant_id if tenant_id is not None else getattr(user, "tenant_id", 0)
    user_id = user_id if user_id is not None else user.id
    stmt = select(Canvas).where(
        Canvas.id == canvas_id,
        Canvas.tenant_id == tenant_id,
        Canvas.user_id == user_id
    )
    canvas = await db.scalar(stmt)
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    canvas.nodes = json.dumps(await sanitize_data(payload.nodes), ensure_ascii=False)
    canvas.edges = json.dumps(await sanitize_data(payload.edges), ensure_ascii=False)
    canvas.title = await replace_sensitive(payload.title)
    await db.commit()
    await db.refresh(canvas)
    return canvas

@router.delete("/{canvas_id}")
async def delete_canvas(
    canvas_id: int,
    tenant_id: int | None = None,
    user_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    tenant_id = tenant_id if tenant_id is not None else getattr(user, "tenant_id", 0)
    user_id = user_id if user_id is not None else user.id
    stmt = select(Canvas).where(
        Canvas.id == canvas_id,
        Canvas.tenant_id == tenant_id,
        Canvas.user_id == user_id
    )
    canvas = await db.scalar(stmt)
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    await db.delete(canvas)
    await db.commit()
    return {"msg": "删除成功"}

@router.get("/{canvas_id}/timeline")
async def export_timeline(
    canvas_id: int,
    tenant_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(Canvas).where(
        Canvas.id == canvas_id,
        Canvas.tenant_id == tenant_id,
        Canvas.user_id == user_id
    )
    canvas = await db.scalar(stmt)
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    nodes = json.loads(canvas.nodes) if canvas.nodes else []
    edges = json.loads(canvas.edges) if canvas.edges else []
    ok, errs = validate_timeline_nodes(nodes, edges)
    if not ok:
        raise HTTPException(status_code=400, detail="; ".join(errs))
    node_map = {n["id"]: n for n in nodes}
    source_to_target = {e["source"]: e["target"] for e in edges}
    timeline = []
    visited = set()
    all_targets = set(e["target"] for e in edges)
    start_ids = [nid for nid in node_map if nid not in all_targets]
    for sid in start_ids:
        current = sid
        while current and current not in visited:
            visited.add(current)
            nd = node_map[current]
            timeline.append({
                "node_id": nd["id"],
                "label": nd["data"]["label"],
                "category": nd["data"]["category"],
                "duration": nd["data"]["duration"],
                "config": nd["data"]["config"]
            })
            current = source_to_target.get(current)
    return {"timeline": timeline, "canvas_title": canvas.title}

# 快照
@router.post("/snapshot", response_model=SnapshotOut)
async def create_snapshot(
    data: SnapshotCreate,
    tenant_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(Canvas).where(Canvas.id == data.canvas_id, Canvas.tenant_id == tenant_id, Canvas.user_id == user_id)
    canvas = await db.scalar(stmt)
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    snap = CanvasSnapshot(
        canvas_id=data.canvas_id,
        title=data.title,
        nodes=canvas.nodes,
        edges=canvas.edges
    )
    db.add(snap)
    await db.commit()
    await db.refresh(snap)
    return snap

@router.get("/snapshot/list", response_model=dict)
async def list_snapshot(
    canvas_id: int,
    tenant_id: int,
    user_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(CanvasSnapshot).where(CanvasSnapshot.canvas_id == canvas_id).order_by(desc(CanvasSnapshot.created_at))
    total_stmt = select(CanvasSnapshot).where(CanvasSnapshot.canvas_id == canvas_id)
    res = await db.execute(stmt.offset((page - 1) * size).limit(size))
    total_res = await db.execute(total_stmt)
    items = [
        {
            "id": s.id,
            "canvas_id": s.canvas_id,
            "title": s.title,
            "nodes": s.nodes,
            "edges": s.edges,
            "created_at": s.created_at,
        }
        for s in res.scalars().all()
    ]
    total = len(total_res.scalars().all())
    return {"list": items, "total": total, "page": page, "size": size}

@router.post("/snapshot/{snap_id}/restore")
async def restore_snapshot(
    snap_id: int,
    tenant_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(CanvasSnapshot).where(CanvasSnapshot.id == snap_id)
    snap = await db.scalar(stmt)
    if not snap:
        raise HTTPException(status_code=404, detail="快照不存在")
    c_stmt = select(Canvas).where(Canvas.id == snap.canvas_id, Canvas.tenant_id == tenant_id, Canvas.user_id == user_id)
    canvas = await db.scalar(c_stmt)
    if not canvas:
        raise HTTPException(status_code=403, detail="无权限")
    canvas.nodes = snap.nodes
    canvas.edges = snap.edges
    await db.commit()
    return {"msg": "快照恢复成功"}

# 分享
@router.post("/share", response_model=ShareOut)
async def create_share(
    data: ShareCreate,
    tenant_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(Canvas).where(Canvas.id == data.canvas_id, Canvas.tenant_id == tenant_id, Canvas.user_id == user_id)
    canvas = await db.scalar(stmt)
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    share_code = uuid.uuid4().hex[:16]
    expire = None
    if data.expire_hours:
        expire = datetime.utcnow() + timedelta(hours=data.expire_hours)
    share = CanvasShare(
        canvas_id=data.canvas_id,
        share_code=share_code,
        password=data.password,
        readonly=data.readonly,
        expire_at=expire
    )
    db.add(share)
    await db.commit()
    await db.refresh(share)
    return share

@router.get("/share/{share_code}")
async def get_shared_canvas(
    share_code: str,
    password: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    stmt = select(CanvasShare).where(CanvasShare.share_code == share_code)
    share = await db.scalar(stmt)
    if not share:
        raise HTTPException(status_code=404, detail="分享链接不存在")
    if share.expire_at and share.expire_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="分享已过期")
    if share.password and share.password != password:
        raise HTTPException(status_code=401, detail="密码错误")
    c_stmt = select(Canvas).where(Canvas.id == share.canvas_id)
    canvas = await db.scalar(c_stmt)
    return {
        "canvas": canvas,
        "readonly": share.readonly
    }

# 提交渲染任务
@router.post("/submit_render")
async def submit_render(
    payload: RenderSubmitPayload,
    tenant_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(Canvas).where(Canvas.id == payload.canvas_id, Canvas.tenant_id == tenant_id, Canvas.user_id == user_id)
    canvas = await db.scalar(stmt)
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    nodes = json.loads(canvas.nodes) if canvas.nodes else []
    edges = json.loads(canvas.edges) if canvas.edges else []
    ok, errs = validate_timeline_nodes(nodes, edges)
    if not ok:
        raise HTTPException(status_code=400, detail="; ".join(errs))
    timeline = (await export_timeline(payload.canvas_id, tenant_id, user_id, db, user))["timeline"]
    rt = RenderTask(
        tenant_id=tenant_id,
        user_id=user_id,
        canvas_id=payload.canvas_id,
        title=payload.title,
        timeline_json=json.dumps(timeline),
        status="pending"
    )
    db.add(rt)
    await db.commit()
    await db.refresh(rt)
    return {"msg": "渲染任务已提交", "render_task_id": rt.id}
