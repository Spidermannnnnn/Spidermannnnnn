"""Agent 一键编排路由（P1-1，/api/v1/agent）。

能力：
  POST /runs            解析剧本 → 匹配素材 → 落地镜头（可选立即批量出片）
  GET  /runs            编排任务列表
  GET  /runs/{id}       任务详情（回读镜头实时状态）
  POST /runs/{id}/enqueue  补跑尚未入队的镜头
  POST /runs/{id}/rerun    重跑失败镜头

计费 / 通道解析 / Celery 调度统一复用 production._enqueue，本模块只做编排与状态聚合。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from src.core.auth import get_current_user
from src.core.billing import tenant_of
from src.core.webhook import dispatch as webhook_dispatch
from src.db.database import AsyncSessionLocal
from src.models.agent_run import AgentRun
from src.models.drama import Drama
from src.models.production import ProdAsset, ProdShot
from src.models.script import Script
from src.routers.production import RenderIn, _enqueue

router = APIRouter(prefix="/api/v1/agent", tags=["Agent 一键编排"])

_EP_RE = re.compile(r"第\s*(\d+)\s*集")
_SPEAKER_RE = re.compile(r"^([^：:]{1,12})[：:]\s*(.*)$")
_NAME_NOISE = re.compile(r"[（(「」\"'\s]")


# ---------- 剧本解析（纯函数，便于单测） ----------
def _clean_name(text: str) -> str:
    return _NAME_NOISE.sub("", text or "").strip()


def parse_script_to_shots(content: str) -> list[dict]:
    """把自由文本剧本切成镜头草稿。

    返回 [{episode, title, scene, prompt, dialogue, speaker}]，
    scene 为场景描述（可能为空），dialogue 为台词（描述镜头为空）。
    """
    content = (content or "").strip()
    if not content:
        return []

    blocks = _EP_RE.split(content)
    # split 结果形如 [前置, 集号1, 块1, 集号2, 块2, ...]
    episodes: list[tuple[int, str]] = []
    for i, block in enumerate(blocks):
        block = block.strip()
        if not block:
            continue
        if i % 2 == 1 and block.isdigit():
            continue  # 集号占位
        ep = int(blocks[i - 1]) if i > 0 and blocks[i - 1].isdigit() else 1
        episodes.append((ep, block))

    drafts: list[dict] = []
    current_scene = ""
    for ep, block in episodes:
        for raw in block.splitlines():
            line = raw.strip()
            if not line:
                continue
            # 跳过剧名 / 人物小传等非镜头行
            if line.startswith("【剧名】") or "人物小传" in line:
                continue

            m = _SPEAKER_RE.match(line)
            is_scene = line.startswith("【") and ("场景" in line or "地点" in line) \
                or line.startswith("场景") or line.startswith("地点")

            if is_scene:
                current_scene = line.strip("【】").replace("场景", "").replace("地点", "").strip()
                continue

            if m:
                speaker = _clean_name(m.group(1))
                dialogue = m.group(2).strip()
                title = f"{speaker}：{dialogue[:10]}" if speaker else dialogue[:12]
                prompt = f"{current_scene}。{speaker}：{dialogue}" if current_scene else f"{speaker}：{dialogue}"
                drafts.append({
                    "episode": ep, "title": title, "scene": current_scene,
                    "prompt": prompt, "dialogue": dialogue, "speaker": speaker,
                })
            else:
                title = line[:12]
                prompt = f"{current_scene}。{line}" if current_scene else line
                drafts.append({
                    "episode": ep, "title": title, "scene": current_scene,
                    "prompt": prompt, "dialogue": "", "speaker": "",
                })
    return drafts


# ---------- schemas ----------
class RunIn(BaseModel):
    drama_id: int
    script_id: int | None = None
    script_content: str | None = None
    episode: int = 1
    name: str | None = None
    auto_enqueue: bool = True
    quality: str = "draft"
    provider: str = "auto"
    model_id: str | None = None
    aspect: str = "9:16"
    # 前端预览后微调的镜头草稿；非空则跳过剧本解析，直接按此落地
    drafts: list[dict] | None = None
    aspect: str = "9:16"


# ---------- helpers ----------
def _run_dict(r: AgentRun) -> dict:
    return {
        "id": r.id, "tenant_id": r.tenant_id, "user_id": r.user_id,
        "drama_id": r.drama_id, "script_id": r.script_id, "name": r.name,
        "status": r.status, "config": r.config or {}, "steps": r.steps or [],
        "shots": r.shots or [], "source": r.source or [],
        "total": r.total, "done": r.done, "failed": r.failed,
        "error": r.error or "", "created_at": str(r.created_at),
        "finished_at": str(r.finished_at) if r.finished_at else None,
    }


async def _load_run(sess, run_id: int, tenant_id: int) -> AgentRun:
    r = await sess.get(AgentRun, run_id)
    if not r or int(r.tenant_id) != int(tenant_id):
        raise HTTPException(status_code=404, detail="编排任务不存在")
    return r


async def _match_assets(sess, tenant_id: int, drafts: list[dict]) -> list[dict]:
    """按 speaker / scene 文本匹配同租户角色、场景资产。"""
    chars = (await sess.execute(
        select(ProdAsset).where(ProdAsset.tenant_id == tenant_id, ProdAsset.kind == "character")
    )).scalars().all()
    scenes = (await sess.execute(
        select(ProdAsset).where(ProdAsset.tenant_id == tenant_id, ProdAsset.kind == "scene")
    )).scalars().all()

    def _hit(text: str, assets) -> int | None:
        if not text:
            return None
        t = _clean_name(text)
        if not t:
            return None
        for a in assets:
            an = _clean_name(a.name)
            if an and (an in t or t in an):
                return a.id
        return None

    out: list[dict] = []
    for d in drafts:
        char_id = _hit(d.get("speaker"), chars)
        scene_id = _hit(d.get("scene"), scenes)
        voice_id = None
        if char_id is not None:
            for a in chars:
                if a.id == char_id:
                    voice_id = a.voice_id
                    break
        out.append({**d, "character_ids": [char_id] if char_id is not None else [],
                    "scene_id": scene_id, "voice_id": voice_id})
    return out


async def _enqueue_shots(sess, shot_rows: list[dict], payload: RenderIn, principal) -> tuple[int, int, list[dict]]:
    """对镜头清单逐条入队，返回 (done, failed, 更新后的 rows)。

    入队失败镜头在同一轮内自动重试一次（瞬时额度/通道抖动兜底）。
    """
    done = failed = 0
    rows = list(shot_rows)
    for row in rows:
        shot = await sess.get(ProdShot, row["shot_id"])
        if not shot or int(shot.tenant_id) != int(tenant_of(principal)):
            row["status"] = "failed"
            failed += 1
            continue
        try:
            await _enqueue(shot.id, payload, principal, rerender=False)
            row["status"] = "queued"
            done += 1
        except HTTPException as exc:
            # 自动重试一次
            try:
                await _enqueue(shot.id, payload, principal, rerender=False)
                row["status"] = "queued"
                done += 1
            except HTTPException as exc2:
                row["status"] = "failed"
                shot.last_error = str(exc2.detail)
                await sess.commit()
                failed += 1
    return done, failed, rows


# ---------- 端点 ----------
async def execute_run(payload: RunIn, principal) -> dict:
    """编排核心：解析剧本/草稿 → 匹配素材 → 落地镜头 → 自动入队（站内/开放端点复用）。"""
    tenant_id = tenant_of(principal)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, payload.drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")

        # 取剧本文本：优先 script_id，其次显式 script_content
        content = payload.script_content or ""
        script_id = payload.script_id
        if script_id is not None:
            script = await sess.get(Script, script_id)
            if not script or int(script.tenant_id or 0) != int(tenant_id):
                raise HTTPException(status_code=404, detail="剧本不存在")
            content = script.content or ""

    # 前端预览微调后的草稿优先；否则解析剧本并自动匹配素材
    if payload.drafts and len(payload.drafts):
        bound = [{
            "title": d.get("title") or "镜头", "prompt": d.get("prompt") or "",
            "dialogue": d.get("dialogue") or "", "speaker": d.get("speaker") or "",
            "character_ids": d.get("character_ids") or [],
            "scene_id": d.get("scene_id"), "voice_id": d.get("voice_id"),
            "episode": d.get("episode") or payload.episode,
        } for d in payload.drafts]
        source = bound
    else:
        if not content.strip():
            raise HTTPException(status_code=400, detail="剧本内容为空，无法拆镜")
        drafts = parse_script_to_shots(content)
        if not drafts:
            raise HTTPException(status_code=400, detail="剧本未解析出任何镜头")
        async with AsyncSessionLocal() as sess:
            bound = await _match_assets(sess, tenant_id, drafts)
        source = drafts

    async with AsyncSessionLocal() as sess:
        run = AgentRun(
            tenant_id=tenant_id, user_id=principal.id, drama_id=payload.drama_id,
            script_id=script_id, name=payload.name or f"编排 {datetime.utcnow():%Y-%m-%d %H:%M}",
            status=AgentRun.STATUS_RUNNING, source=source,
            config={"auto_enqueue": payload.auto_enqueue, "quality": payload.quality,
                    "provider": payload.provider, "model_id": payload.model_id,
                    "aspect": payload.aspect, "episode": payload.episode},
            steps=[{"key": "parse", "label": "解析剧本", "status": "done", "note": f"解析出 {len(bound)} 个镜头"},
                    {"key": "bind", "label": "匹配素材", "status": "done", "note": "已按角色/场景自动匹配资产"},
                    {"key": "shots", "label": "落地镜头", "status": "running", "note": ""},
                    {"key": "enqueue", "label": "批量出片", "status": "pending", "note": ""}],
            shots=[], total=len(bound), done=0, failed=0,
        )
        sess.add(run)
        await sess.commit()
        await sess.refresh(run)

    shot_rows: list[dict] = []
    async with AsyncSessionLocal() as sess:
        base_seq = int((await sess.scalar(
            select(func.max(ProdShot.seq)).where(
                ProdShot.drama_id == payload.drama_id,
                ProdShot.episode == payload.episode))) or 0)
        for idx, d in enumerate(bound):
            shot = ProdShot(
                tenant_id=tenant_id, drama_id=payload.drama_id, episode=payload.episode,
                seq=base_seq + idx + 1, title=d["title"], prompt=d["prompt"], dialogue=d["dialogue"],
                voice_id=d.get("voice_id"), duration_sec=5.0, aspect=payload.aspect,
                character_ids=d.get("character_ids") or [], scene_id=d.get("scene_id"),
                provider=payload.provider, model_id=payload.model_id, quality=payload.quality,
            )
            sess.add(shot)
            await sess.commit()
            await sess.refresh(shot)
            shot_rows.append({
                "shot_id": shot.id, "seq": base_seq + idx + 1, "title": d["title"],
                "character_ids": d.get("character_ids") or [], "scene_id": d.get("scene_id"),
                "status": "draft",
            })

        render_in = RenderIn(quality=payload.quality, provider=payload.provider, model_id=payload.model_id)
        done = failed = 0
        enqueue_step = "skipped"
        if payload.auto_enqueue:
            done, failed, shot_rows = await _enqueue_shots(sess, shot_rows, render_in, principal)
            enqueue_step = "done" if failed == 0 else ("partial" if done > 0 else "failed")
        else:
            for row in shot_rows:
                row["status"] = "draft"

        run = await sess.get(AgentRun, run.id)
        run.shots = shot_rows
        run.total = len(shot_rows)
        run.done = done if payload.auto_enqueue else 0
        run.failed = failed
        run.steps = [
            {"key": "parse", "label": "解析剧本", "status": "done", "note": f"解析出 {len(shot_rows)} 个镜头"},
            {"key": "bind", "label": "匹配素材", "status": "done", "note": "已按角色/场景自动匹配资产"},
            {"key": "shots", "label": "落地镜头", "status": "done", "note": f"落地 {len(shot_rows)} 个镜头"},
            {"key": "enqueue", "label": "批量出片", "status": enqueue_step,
             "note": "未开启自动出片" if not payload.auto_enqueue else f"入队 {done}，失败 {failed}"},
        ]
        if not payload.auto_enqueue:
            run.status = AgentRun.STATUS_DONE
        elif failed == 0:
            run.status = AgentRun.STATUS_DONE
        elif done == 0:
            run.status = AgentRun.STATUS_FAILED
        else:
            run.status = AgentRun.STATUS_PARTIAL
        run.finished_at = datetime.utcnow()
        await sess.commit()
        await sess.refresh(run)
        await webhook_dispatch(run.tenant_id, "agent.done", {
            "run_id": run.id, "drama_id": run.drama_id, "name": run.name,
            "status": run.status, "total": run.total, "done": run.done,
            "failed": run.failed, "shots": run.shots or [],
        })
        return _run_dict(run)


@router.post("/runs")
async def create_run(payload: RunIn, user=Depends(get_current_user)):
    return await execute_run(payload, user)


@router.post("/runs/parse")
async def parse_run(payload: RunIn, user=Depends(get_current_user)):
    """只解析剧本并匹配素材，返回可编辑草稿（不落地镜头、不入队）。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, payload.drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        content = payload.script_content or ""
        if payload.script_id is not None:
            script = await sess.get(Script, payload.script_id)
            if not script or int(script.tenant_id or 0) != int(tenant_id):
                raise HTTPException(status_code=404, detail="剧本不存在")
            content = script.content or ""
    if not content.strip():
        raise HTTPException(status_code=400, detail="剧本内容为空，无法拆镜")
    drafts = parse_script_to_shots(content)
    if not drafts:
        raise HTTPException(status_code=400, detail="剧本未解析出任何镜头")
    async with AsyncSessionLocal() as sess:
        bound = await _match_assets(sess, tenant_id, drafts)
    return {"drafts": bound}


@router.get("/runs")
async def list_runs(
    drama_id: int | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    user=Depends(get_current_user),
):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        stmt = select(AgentRun).where(AgentRun.tenant_id == tenant_id)
        if drama_id is not None:
            stmt = stmt.where(AgentRun.drama_id == drama_id)
        total = await sess.scalar(select(func.count()).select_from(stmt.subquery()))
        res = await sess.execute(stmt.order_by(desc(AgentRun.id)).offset((page - 1) * size).limit(size))
        return {"list": [_run_dict(r) for r in res.scalars().all()],
                "total": total, "page": page, "size": size}


@router.get("/runs/{run_id}")
async def get_run(run_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        r = await _load_run(sess, run_id, tenant_id)
        # 回读镜头实时状态（出片进度会在 Celery 任务里更新）
        rows = list(r.shots or [])
        for row in rows:
            shot = await sess.get(ProdShot, row["shot_id"])
            if shot:
                row["status"] = shot.status
                row["output_url"] = shot.output_url
        r.shots = rows
        return _run_dict(r)


@router.post("/runs/{run_id}/enqueue")
async def enqueue_pending(run_id: int, user=Depends(get_current_user)):
    """补跑：把仍是 draft / 未出片的镜头批量入队。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        r = await _load_run(sess, run_id, tenant_id)
        pending = [s for s in (r.shots or []) if s.get("status") in {"draft", "failed", "queued"}]
        if not pending:
            raise HTTPException(status_code=400, detail="没有需要入队的镜头")
        render_in = RenderIn(quality=(r.config or {}).get("quality", "draft"),
                              provider=(r.config or {}).get("provider", "auto"),
                              model_id=(r.config or {}).get("model_id"))
        done, failed, rows = await _enqueue_shots(sess, list(r.shots or []), render_in, user)
        r.shots = rows
        r.done = done
        r.failed = failed
        r.status = AgentRun.STATUS_DONE if failed == 0 else AgentRun.STATUS_PARTIAL
        r.finished_at = datetime.utcnow()
        await sess.commit()
        await sess.refresh(r)
        await webhook_dispatch(r.tenant_id, "agent.done", {
            "run_id": r.id, "drama_id": r.drama_id, "name": r.name,
            "status": r.status, "total": r.total, "done": r.done,
            "failed": r.failed, "shots": r.shots or [],
        })
        return _run_dict(r)


@router.post("/runs/{run_id}/rerun")
async def rerun_failed(run_id: int, user=Depends(get_current_user)):
    """重跑：仅重跑状态为 failed 的镜头。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        r = await _load_run(sess, run_id, tenant_id)
        failed_rows = [s for s in (r.shots or []) if s.get("status") == "failed"]
        if not failed_rows:
            raise HTTPException(status_code=400, detail="没有失败的镜头需要重跑")
        render_in = RenderIn(quality=(r.config or {}).get("quality", "draft"),
                              provider=(r.config or {}).get("provider", "auto"),
                              model_id=(r.config or {}).get("model_id"))
        done, failed, rows = await _enqueue_shots(sess, list(r.shots or []), render_in, user)
        r.shots = rows
        r.done = done
        r.failed = failed
        r.status = AgentRun.STATUS_DONE if failed == 0 else AgentRun.STATUS_PARTIAL
        r.finished_at = datetime.utcnow()
        await sess.commit()
        await sess.refresh(r)
        await webhook_dispatch(r.tenant_id, "agent.done", {
            "run_id": r.id, "drama_id": r.drama_id, "name": r.name,
            "status": r.status, "total": r.total, "done": r.done,
            "failed": r.failed, "shots": r.shots or [],
        })
        return _run_dict(r)
