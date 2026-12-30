"""创作生产线 v2：资产库 / 分镜 / 样片成片 / 局部重拍 / 发布预审。

设计取舍（对标头部厂商时最容易做错的三件事）：
  1. 资产必须是一等公民：分镜引用资产 id，不引用文件 URL。否则跨集一致性无从谈起。
  2. 生成必须按镜头：整剧一条任务重跑，改一个细节要等全部重来，没人受得了。
  3. 上架前必须有预审：平台侧下架一次，损失远大于预审 30 秒。
"""
from __future__ import annotations

import asyncio
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select

from src.config import settings
from src.core.auth import get_current_user
from src.core.billing import (METER_CLOUD, METER_MINUTES, QuotaError, add_cloud_seconds,
                              reserve_for_meter, reserve_render_minutes, tenant_of)
from src.core.content_moderation import moderate_text, moderate_video
from src.core.storage import fetch_object_to
from src.core.timeline_compose import merge_config as merge_timeline_config
from src.core.video_provider import ProviderUnavailable, provider_health, resolve_provider
from src.core import model_registry
from src.core.pricing import get_pricing, upsert_pricing, rate_for_model
from src.core.consistency import compare, fingerprint, _ref_list
from src.core import face_embed
from src.db.database import AsyncSessionLocal
from src.models.drama import Drama
from src.models.production import ProdAsset, ProdReview, ProdShot, ProdTimeline
from src.tasks.prod_shot_task import render_prod_shot
from src.tasks.timeline_task import export_timeline

router = APIRouter(prefix="/api/v1/production", tags=["创作生产线"])

ASSET_KINDS = {"character", "scene", "prop", "costume", "voice"}
SHOT_TERMINAL = {"ready", "failed", "approved"}


# ---------- schemas ----------
class AssetIn(BaseModel):
    kind: str
    name: str = Field(min_length=1, max_length=100)
    drama_id: int | None = None
    description: str = ""
    ref_images: list[str] = Field(default_factory=list)
    views: dict = Field(default_factory=dict)
    seed: str | None = None
    cross_drama: bool = True
    consistency: dict = Field(default_factory=dict)
    voice_id: str | None = None
    thumb_url: str | None = None
    shared: bool = False
    meta: dict = Field(default_factory=dict)


class AssetPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    ref_images: list[str] | None = None
    views: dict | None = None
    seed: str | None = None
    cross_drama: bool | None = None
    consistency: dict | None = None
    voice_id: str | None = None
    thumb_url: str | None = None
    shared: bool | None = None
    meta: dict | None = None
    status: str | None = None


class PricingIn(BaseModel):
    draft_per_min: float | None = None
    final_per_min: float | None = None
    cloud_price_per_sec: float | None = None
    cloud_cost_per_sec: float | None = None
    cloud_min_purchase_sec: int | None = None
    model_rates: dict[str, dict] | None = None
    note: str = ""


class CompareIn(BaseModel):
    asset_id_a: int
    asset_id_b: int


class ShotIn(BaseModel):
    drama_id: int
    episode: int = 1
    seq: int | None = None
    title: str = ""
    prompt: str = ""
    dialogue: str = ""
    voice_id: str | None = None
    duration_sec: float = Field(default=5.0, ge=1.0, le=60.0)
    aspect: Literal["9:16", "16:9", "1:1", "4:5"] = "9:16"
    character_ids: list[int] = Field(default_factory=list)
    scene_id: int | None = None
    shot_grid: dict = Field(default_factory=dict)
    lighting: dict = Field(default_factory=dict)
    extend: dict = Field(default_factory=dict)
    replay_url: str | None = None
    provider: str = "auto"
    model_id: str | None = None
    quality: Literal["draft", "final"] = "draft"


class ShotPatch(BaseModel):
    title: str | None = None
    prompt: str | None = None
    dialogue: str | None = None
    voice_id: str | None = None
    duration_sec: float | None = Field(default=None, ge=1.0, le=60.0)
    aspect: Literal["9:16", "16:9", "1:1", "4:5"] | None = None
    character_ids: list[int] | None = None
    scene_id: int | None = None
    shot_grid: dict | None = None
    lighting: dict | None = None
    extend: dict | None = None
    replay_url: str | None = None
    seq: int | None = None
    model_id: str | None = None


class RenderIn(BaseModel):
    quality: Literal["draft", "final"] = "draft"
    provider: str = "auto"
    model_id: str | None = None


# ---------- helpers ----------
def _shot_dict(s: ProdShot) -> dict:
    return {
        "id": s.id, "drama_id": s.drama_id, "episode": s.episode, "seq": s.seq,
        "title": s.title, "prompt": s.prompt, "duration_sec": s.duration_sec,
        "dialogue": s.dialogue or "", "voice_id": s.voice_id,
        "aspect": s.aspect, "character_ids": s.character_ids or [],
        "scene_id": s.scene_id,
        "model_id": s.model_id,
        "shot_grid": s.shot_grid or {}, "lighting": s.lighting or {},
        "extend": s.extend or {}, "replay_url": s.replay_url,
        "provider": s.provider, "quality": s.quality,
        "status": s.status, "task_id": s.task_id, "output_url": s.output_url,
        "last_error": s.last_error, "version": s.version,
        "created_at": s.created_at, "updated_at": s.updated_at,
    }


def _asset_dict(a: ProdAsset) -> dict:
    return {
        "id": a.id, "tenant_id": a.tenant_id, "drama_id": a.drama_id, "kind": a.kind,
        "name": a.name, "description": a.description, "ref_images": a.ref_images or [],
        "views": a.views or {}, "seed": a.seed, "cross_drama": bool(a.cross_drama),
        "consistency": a.consistency or {},
        "voice_id": a.voice_id, "thumb_url": a.thumb_url, "meta": a.meta or {},
        "owner_id": a.owner_id, "shared": bool(a.shared),
        "status": a.status, "created_at": a.created_at, "updated_at": a.updated_at,
    }


def estimate_minutes(duration_sec: float, quality: str, pricing: dict | None = None) -> float:
    """按镜头时长折算分钟额度：样片单价低、成片高，和真实成本挂钩。

    pricing 为 core.pricing.get_pricing() 合并结果；缺省回退 settings 默认单价。
    """
    p = pricing or {}
    if quality == "draft":
        per_min = p.get("draft_per_min", settings.SHOT_DRAFT_COST_PER_MIN)
    else:
        per_min = p.get("final_per_min", settings.SHOT_FINAL_COST_PER_MIN)
    return round(max(0.05, (float(duration_sec) / 60.0) * per_min), 2)


def _apply_fingerprint(a: ProdAsset) -> None:
    """按当前字段重算一致性指纹并写回 consistency（保留既有 version / 向量）。"""
    cons = dict(a.consistency or {})
    cons["fingerprint"] = fingerprint(a)
    cons.setdefault("version", 1)
    # 人脸/特征向量钩子：提取器未接入时返回 None，不覆盖已有 embedding
    vec = face_embed.extract_embedding_from_images(_ref_list(a))
    if vec:
        cons["embedding"] = vec
    a.consistency = cons


async def _get_shot(sess, shot_id: int, tenant_id: int) -> ProdShot:
    shot = await sess.get(ProdShot, shot_id)
    if not shot or int(shot.tenant_id) != int(tenant_id):
        raise HTTPException(status_code=404, detail="镜头不存在")
    return shot
# ---------- 资产库 ----------
@router.get("/assets")
async def list_assets(drama_id: int | None = None, kind: str | None = None,
                      shared: bool | None = None,
                      cross_drama: bool | None = None,
                      include_cross: bool = True,
                      limit: int = Query(default=100, le=500), user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        stmt = select(ProdAsset).where(ProdAsset.tenant_id == tenant_id)
        if drama_id is not None:
            if include_cross:
                # 本剧资产 + 他剧已开放跨剧目复用的资产
                stmt = stmt.where(or_(ProdAsset.drama_id == drama_id,
                                      ProdAsset.cross_drama == True))  # noqa: E712
            else:
                stmt = stmt.where(ProdAsset.drama_id == drama_id)
        if kind:
            stmt = stmt.where(ProdAsset.kind == kind)
        if shared is not None:
            stmt = stmt.where(ProdAsset.shared == shared)
        if cross_drama is not None:
            stmt = stmt.where(ProdAsset.cross_drama == cross_drama)
        res = await sess.execute(stmt.order_by(desc(ProdAsset.id)).limit(limit))
        return {"data": [_asset_dict(a) for a in res.scalars().all()]}


@router.post("/assets/compare")
async def compare_assets(payload: CompareIn, user=Depends(get_current_user)):
    """跨剧目素材一致性比对：输出指纹/种子匹配、相似度与分级结论。"""
    tenant_id = tenant_of(user)
    if payload.asset_id_a == payload.asset_id_b:
        raise HTTPException(status_code=400, detail="请选择两个不同的素材")
    async with AsyncSessionLocal() as sess:
        a = await sess.get(ProdAsset, payload.asset_id_a)
        b = await sess.get(ProdAsset, payload.asset_id_b)
        if not a or int(a.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="素材 A 不存在或不属于本租户")
        if not b or int(b.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="素材 B 不存在或不属于本租户")
        return {"data": compare(a, b)}


@router.post("/assets")
async def create_asset(payload: AssetIn, user=Depends(get_current_user)):
    if payload.kind not in ASSET_KINDS:
        raise HTTPException(status_code=400, detail=f"kind 必须是 {sorted(ASSET_KINDS)}")
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        if payload.drama_id is not None:
            drama = await sess.get(Drama, payload.drama_id)
            if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
                raise HTTPException(status_code=404, detail="剧目不存在")
        a = ProdAsset(tenant_id=tenant_id, owner_id=getattr(user, "id", None), **payload.model_dump())
        sess.add(a)
        await sess.commit()
        await sess.refresh(a)
        _apply_fingerprint(a)
        await sess.commit()
        await sess.refresh(a)
        return _asset_dict(a)


@router.get("/assets/{asset_id}")
async def get_asset(asset_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        a = await sess.get(ProdAsset, asset_id)
        if not a or int(a.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="资产不存在")
        return _asset_dict(a)


@router.patch("/assets/{asset_id}")
async def update_asset(asset_id: int, payload: AssetPatch, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        a = await sess.get(ProdAsset, asset_id)
        if not a or int(a.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="资产不存在")
        for k, v in payload.model_dump(exclude_unset=True).items():
            setattr(a, k, v)
        _apply_fingerprint(a)
        await sess.commit()
        await sess.refresh(a)
        return _asset_dict(a)


@router.delete("/assets/{asset_id}")
async def delete_asset(asset_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        a = await sess.get(ProdAsset, asset_id)
        if not a or int(a.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="资产不存在")
        # 软删：分镜还引用着这个 id，硬删会让历史分镜查不到角色
        a.status = "archived"
        await sess.commit()
        return {"ok": True, "status": "archived"}


# ---------- 分镜 ----------
@router.get("/shots")
async def list_shots(drama_id: int, episode: int | None = None,
                     limit: int = Query(default=200, le=500), user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        stmt = select(ProdShot).where(ProdShot.tenant_id == tenant_id, ProdShot.drama_id == drama_id)
        if episode is not None:
            stmt = stmt.where(ProdShot.episode == episode)
        res = await sess.execute(stmt.order_by(ProdShot.episode, ProdShot.seq, ProdShot.id).limit(limit))
        rows = res.scalars().all()
        total = sum(float(r.duration_sec or 0) for r in rows)
        return {"data": [_shot_dict(r) for r in rows],
                "summary": {"count": len(rows), "total_duration": round(total, 1),
                            "ready": sum(1 for r in rows if r.status == "ready"),
                            "failed": sum(1 for r in rows if r.status == "failed")}}


@router.post("/shots")
async def create_shot(payload: ShotIn, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    if payload.duration_sec > settings.SHOT_MAX_DURATION_SEC:
        raise HTTPException(status_code=400,
                            detail=f"单镜头时长不能超过 {settings.SHOT_MAX_DURATION_SEC} 秒")
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, payload.drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        seq = payload.seq
        if seq is None:
            res = await sess.execute(
                select(func.max(ProdShot.seq)).where(ProdShot.drama_id == payload.drama_id,
                                                    ProdShot.episode == payload.episode)
            )
            seq = int(res.scalar() or 0) + 1
        s = ProdShot(tenant_id=tenant_id, **{**payload.model_dump(), "seq": seq})
        sess.add(s)
        await sess.commit()
        await sess.refresh(s)
        return _shot_dict(s)


@router.get("/shots/{shot_id}")
async def get_shot(shot_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        s = await _get_shot(sess, shot_id, tenant_of(user))
        return _shot_dict(s)


@router.patch("/shots/{shot_id}")
async def update_shot(shot_id: int, payload: ShotPatch, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        s = await _get_shot(sess, shot_id, tenant_of(user))
        if s.status in {"queued", "generating"}:
            raise HTTPException(status_code=409, detail="镜头正在生成，先等任务结束再改")
        for k, v in payload.model_dump(exclude_unset=True).items():
            setattr(s, k, v)
        await sess.commit()
        await sess.refresh(s)
        return _shot_dict(s)


@router.delete("/shots/{shot_id}")
async def delete_shot(shot_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        s = await _get_shot(sess, shot_id, tenant_of(user))
        if s.status in {"queued", "generating"}:
            raise HTTPException(status_code=409, detail="镜头正在生成，不能删除")
        # version 自增取代物理 DELETE：旧镜头软归档保留为历史版本，产物文件不删除，
        # 后续如需清理再按归档批次走对象生命周期回收。
        s.status = "archived"
        await sess.commit()
        return {"ok": True, "status": "archived"}


async def _enqueue(shot_id: int, payload: RenderIn, user, rerender: bool) -> dict:
    tenant_id = tenant_of(user)
    pricing = await get_pricing(tenant_id)
    async with AsyncSessionLocal() as sess:
        s = await _get_shot(sess, shot_id, tenant_id)
        if s.status in {"queued", "generating"}:
            raise HTTPException(status_code=409, detail="该镜头已有生成任务在跑")
        if rerender and s.status == "draft" and not s.output_url:
            raise HTTPException(status_code=400, detail="还没有样片可重拍，先跑一次 draft")

        # 模型池内选定了具体模型时，按注册表回到底层通道；未指定则沿用 provider/auto
        model_id = (payload.model_id or None)
        provider_kind = model_registry.resolve_provider_kind(model_id)
        provider_arg = provider_kind or payload.provider

        # 先解析出真正会用的 provider：云端与本地是两套计量（秒 vs 分钟），预扣前必须定死
        try:
            prov = resolve_provider(provider_arg)
        except ProviderUnavailable as exc:
            s.last_error = str(exc)
            s.status = "failed"
            await sess.commit()
            raise HTTPException(status_code=400, detail=f"没有可用出片通道：{exc}") from exc

        meter = METER_CLOUD if prov.name == "api" else METER_MINUTES
        duration = float(s.duration_sec or 5.0)
        amount = (round(max(1.0, duration), 2) if meter == METER_CLOUD
                  else estimate_minutes(duration, payload.quality, pricing))
        task_id = uuid.uuid4().hex

        # 两段式：先落库（queued + task_id），再预扣。预扣失败要留下失败记录，不能留悬空 queued
        s.status = "queued"
        s.task_id = task_id
        s.quality = payload.quality
        s.provider = prov.name
        s.model_id = model_id
        s.last_error = ""
        await sess.commit()
        shot_snapshot = _shot_dict(s)

    try:
        unit = "秒" if meter == METER_CLOUD else "分钟"
        await reserve_for_meter(tenant_id, task_id, meter, amount,
                                f"分镜{'云端' if meter == METER_CLOUD else ''}渲染："
                                f"{shot_snapshot['title'] or '镜头'} #{shot_snapshot['seq']} {amount:g}{unit}")
    except QuotaError as exc:
        async with AsyncSessionLocal() as sess:
            s = await sess.get(ProdShot, shot_id)
            if s:
                s.status = "failed"
                s.last_error = str(exc)
                await sess.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    render_prod_shot.delay(shot_id, task_id, tenant_id, amount, payload.quality,
                            prov.name, meter, model_id=model_id)
    async with AsyncSessionLocal() as sess:
        s = await sess.get(ProdShot, shot_id)
        out = _shot_dict(s) if s else shot_snapshot
    out["meter"] = meter
    out["estimate_minutes"] = amount if meter == METER_MINUTES else 0.0
    out["estimate_cloud_seconds"] = amount if meter == METER_CLOUD else 0.0
    out["charged_by"] = "cloud-seconds" if meter == METER_CLOUD else "render-minutes"
    return out


@router.post("/shots/{shot_id}/render")
async def render_shot(shot_id: int, payload: RenderIn, user=Depends(get_current_user)):
    """首次出片：draft 出样片，final 直接出成片。"""
    return await _enqueue(shot_id, payload, user, rerender=False)


@router.post("/shots/{shot_id}/rerender")
async def rerender_shot(shot_id: int, payload: RenderIn, user=Depends(get_current_user)):
    """局部重拍：只重跑这一条镜头，不碰同集其它镜头。"""
    return await _enqueue(shot_id, payload, user, rerender=True)


# ---------- 预审 ----------
def _run_rules(drama: Drama, shots: list[ProdShot]) -> tuple[int, list[dict]]:
    issues: list[dict] = []
    if not shots:
        issues.append({"level": "major", "code": "no_shot", "message": "该剧目还没有任何分镜"})
    for s in shots:
        if s.status != "ready" or not s.output_url:
            issues.append({"level": "major", "code": "shot_not_ready", "shot_id": s.id,
                           "message": f"第{s.episode}集 #{s.seq} 没有可用画面（{s.status}）"})
        if float(s.duration_sec or 0) > settings.SHOT_MAX_DURATION_SEC:
            issues.append({"level": "warn", "code": "duration_over", "shot_id": s.id,
                           "message": f"第{s.episode}集 #{s.seq} 时长 {s.duration_sec}s 超过单镜头上限"})
        if not (s.prompt or "").strip():
            issues.append({"level": "warn", "code": "empty_prompt", "shot_id": s.id,
                           "message": f"第{s.episode}集 #{s.seq} 缺少提示词，后续无法复现"})

    # 合规：AI 生成内容必须有显式标识 + 备案号（《人工智能生成合成内容标识办法》2025-09-01 起）
    if getattr(drama, "ai_generated", True) and not (drama.ai_label_text or "").strip():
        issues.append({"level": "major", "code": "no_ai_label", "message": "AI 生成内容缺少显式标识文案"})
    if not (drama.filing_no or "").strip():
        issues.append({"level": "warn", "code": "no_filing_no", "message": "尚未填写备案号，上架前需补齐"})
    return issues


# 这些 code 不是"内容有问题"，而是"没审成"。fail-closed 时它们一律阻断放行。
MODERATION_GAP_CODES = {
    "moderation_unverified",     # 没配任何视觉审核端点
    "moderation_api_error",      # 配了但调不通 / 返回异常
    "moderation_fetch_failed",   # 素材取不到，抽帧都没做
}


# 预审规则类 major：内容本身没问题，是"还不该上架"（没画面 / 没 AI 标识）
MODERATION_RULE_CODES = {"no_shot", "shot_not_ready", "no_ai_label"}


def _moderation_verdict(issues: list[dict]) -> str:
    """pass = 全部真审过且通过；violation = 模型/敏感词判违规；unverified = 没审成。"""
    majors = [i for i in issues if i.get("level") == "major"]
    if any(i.get("code") not in MODERATION_GAP_CODES for i in majors):
        return "violation"
    if any(i.get("code") in MODERATION_GAP_CODES for i in majors):
        return "unverified"
    return "pass"


async def _moderation_issues(shots: list[ProdShot]) -> tuple[list[dict], dict]:
    """文本层 + 画面层 + 模型层审核，返回 issues 和审核覆盖情况。

    fail-closed（默认）：审核不可用时相关 issue 直接升为 major，预审不会给出 approved，
    而是落到 pending 走人工复核。这条是合规红线——"没审"不等于"通过"。
    """
    from src.core import volc_moderation

    fail_closed = bool(getattr(settings, "MODERATION_FAIL_CLOSED", True))
    issues: list[dict] = []
    text_issues = await moderate_text([f"{s.prompt or ''} {s.dialogue or ''}" for s in shots])
    for i in text_issues:
        i.setdefault("message", "内容命中敏感词库")
        issues.append(i)

    checked = covered = 0
    targets = [s for s in shots if s.output_url and s.status in ("ready", "approved")]
    targets = targets[: max(1, settings.MODERATION_MAX_SHOTS)]
    workdir = Path(tempfile.mkdtemp(prefix="modrev_"))
    for s in targets:
        checked += 1
        local = workdir / f"s{s.id}.mp4"
        if not await asyncio.to_thread(fetch_object_to, s.output_url, local):
            item = {"level": "warn", "code": "moderation_fetch_failed", "shot_id": s.id,
                    "message": f"第{s.episode}集 #{s.seq} 素材取不到，画面未审"}
            if fail_closed:
                item["level"] = "major"
                item["blocking"] = "moderation_unavailable"
            issues.append(item)
            continue
        res = await asyncio.to_thread(moderate_video, str(local))
        covered += 1
        for i in res.issues:
            i["shot_id"] = s.id
            if fail_closed and i["code"] in MODERATION_GAP_CODES:
                i["level"] = "major"
                i["blocking"] = "moderation_unavailable"
            elif i["code"] == "moderation_unverified" and settings.MODERATION_UNVERIFIED_AS_MAJOR:
                i["level"] = "major"
            issues.append(i)
        if res.provided and res.passed is False:
            issues.append({"level": "major", "code": "moderation_rejected", "shot_id": s.id,
                           "message": f"模型审核未通过：{', '.join(res.labels) or 'blocked'}"})

    vision_ok, vision_why = volc_moderation.configured()
    gateway = bool(settings.MODERATION_API_BASE and settings.MODERATION_API_KEY)
    report = {
        "shots_checked": checked,
        "shots_covered": covered,
        "vision_endpoint": vision_ok,
        "gateway_endpoint": gateway,
        "api": bool(vision_ok or gateway),
        "fail_closed": fail_closed,
        "unverified_reason": "" if (vision_ok or gateway) else vision_why,
        "verdict": _moderation_verdict(issues),
    }
    return issues, report


@router.post("/dramas/{drama_id}/submit-review")
async def submit_review(drama_id: int, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        res = await sess.execute(select(ProdShot).where(ProdShot.drama_id == drama_id,
                                                       ProdShot.tenant_id == tenant_id))
        shots = list(res.scalars().all())

        issues = _run_rules(drama, shots)
        mod_issues, mod_report = await _moderation_issues(shots)
        issues.extend(mod_issues)
        majors = sum(1 for i in issues if i["level"] == "major")
        warns = len(issues) - majors
        score = max(0, 100 - majors * 20 - warns * 5)
        # 三态：真有内容问题 -> rejected；只是没审成 -> pending（挂人工复核，不放行）；
        # 全审过且无问题 -> approved。
        # 三类分开判，别把"没审成"误当"内容违规"
        content_majors = [i for i in issues if i["level"] == "major"
                          and i["code"] not in MODERATION_GAP_CODES
                          and i["code"] not in MODERATION_RULE_CODES]
        rule_majors = [i for i in issues if i["level"] == "major"
                       and i["code"] in MODERATION_RULE_CODES]
        gap_majors = [i for i in issues if i["level"] == "major"
                      and i["code"] in MODERATION_GAP_CODES]
        if majors == 0:
            status = "approved"
        elif content_majors or rule_majors:
            status = "rejected"
        elif gap_majors:
            status = "pending"
        else:
            status = "rejected"

        review = ProdReview(tenant_id=tenant_id, drama_id=drama_id, status=status,
                            score=score, issues=issues, reviewer_id=getattr(user, "id", None),
                            decided_at=datetime.utcnow())
        sess.add(review)
        if status == "approved":
            for s in shots:
                if s.status == "ready":
                    s.status = "approved"
        elif status == "pending":
            review.note = "审核不可用，已挂起待人工复核（fail-closed）"
        await sess.commit()
        await sess.refresh(review)
        return {"id": review.id, "drama_id": drama_id, "status": status, "score": score,
                "issues": issues, "count": {"shots": len(shots), "major": majors, "warn": warns},
                "moderation": mod_report,
                "requires_manual_review": status == "pending",
                "publishable": status == "approved",
                "decided_at": review.decided_at}


@router.get("/dramas/{drama_id}/reviews")
async def list_reviews(drama_id: int, limit: int = 10, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(
            select(ProdReview).where(ProdReview.tenant_id == tenant_id, ProdReview.drama_id == drama_id)
            .order_by(desc(ProdReview.id)).limit(limit)
        )
        return {"data": [{"id": r.id, "status": r.status, "score": r.score, "issues": r.issues or [],
                          "created_at": r.created_at, "decided_at": r.decided_at}
                         for r in res.scalars().all()]}


@router.get("/reviews/pending")
async def pending_reviews(limit: int = 50, user=Depends(get_current_user)):
    """挂起待人工复核的剧目（审核不可用导致的 pending），运营每天要看这个队列。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(
            select(ProdReview).where(ProdReview.tenant_id == tenant_id, ProdReview.status == "pending")
            .order_by(desc(ProdReview.id)).limit(limit)
        )
        rows = list(res.scalars().all())
        return {"count": len(rows),
                "data": [{"id": r.id, "drama_id": r.drama_id, "status": r.status,
                          "score": r.score, "note": r.note,
                          "issues": r.issues or [], "created_at": r.created_at}
                         for r in rows]}


@router.post("/reviews/{review_id}/decide")
async def decide_review(review_id: int, payload: dict, user=Depends(get_current_user)):
    """人工复核结论：{"status": "approved"|"rejected", "note": "..."}。

    只有 pending 能改；approved 才把镜头置为 approved 并允许上架。
    """
    status = str(payload.get("status") or "").lower()
    if status not in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail="status 只能是 approved 或 rejected")
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        review = await sess.get(ProdReview, review_id)
        if not review or int(review.tenant_id) != int(tenant_id):
            raise HTTPException(status_code=404, detail="预审记录不存在")
        if review.status != "pending":
            raise HTTPException(status_code=409, detail=f"该记录状态为 {review.status}，无需人工复核")
        review.status = status
        review.note = (str(payload.get("note") or review.note or "")).strip()[:500]
        review.reviewer_id = getattr(user, "id", None)
        review.decided_at = datetime.utcnow()
        if status == "approved":
            res = await sess.execute(select(ProdShot).where(
                ProdShot.drama_id == review.drama_id, ProdShot.tenant_id == tenant_id))
            for s in res.scalars().all():
                if s.status == "ready":
                    s.status = "approved"
        await sess.commit()
        await sess.refresh(review)
        return {"id": review.id, "status": review.status, "note": review.note,
                "reviewer_id": review.reviewer_id, "decided_at": review.decided_at}


@router.get("/providers/models")
async def list_model_pool(modality: str | None = None, user=Depends(get_current_user)):
    """模型池清单：节点上可选的具体模型、所属通道、模态与当前可用性。

    可用性由通道健康探测合并；未配置/未开启权重的模型 available=False，前端据此禁用。
    """
    import asyncio

    health = await asyncio.to_thread(provider_health)
    rows = model_registry.describe_models(health)
    if modality:
        rows = [r for r in rows if r["modality"] == modality]
    return {"data": rows}


@router.get("/providers/models/estimate")
async def estimate_models(
    duration: float = Query(5.0, ge=1.0, le=30.0),
    quality: str = "draft",
    user=Depends(get_current_user),
):
    """按镜头时长 / 档位，对模型池做成本与预计耗时对比。

    - 云端(api)通道：按秒计量，计价 = 秒 × CLOUD_PRICE_PER_SEC，内部成本 = 秒 × CLOUD_COST_PER_SEC；
    - 本地通道：按分钟额度计量，金额 = 分钟 × 档位单价；
    - est_seconds 为经验耗时（非真实 SLA）。可用性由通道健康探测合并。
    """
    import asyncio

    pricing = await get_pricing(tenant_of(user))
    health = await asyncio.to_thread(provider_health)
    rows = model_registry.describe_models(health)
    out: list[dict] = []
    for r in rows:
        is_cloud = r["provider_kind"] == model_registry.P_API
        per_min, cloud_price, cloud_cost = rate_for_model(pricing, r["model_id"], quality, r["provider_kind"])
        if is_cloud:
            amount = round(max(1.0, duration), 2)
            meter = "cloud-seconds"
            charge = round(amount * cloud_price, 2)
            internal_cost = round(amount * cloud_cost, 2)
        else:
            minutes = estimate_minutes(duration, quality, pricing)
            amount = minutes
            meter = "render-minutes"
            charge = round(minutes * per_min, 2)
            internal_cost = minutes
        out.append({
            "model_id": r["model_id"], "label": r["label"], "vendor": r["vendor"],
            "modality": r["modality"], "available": r["available"], "reason": r["reason"],
            "meter": meter, "amount": amount, "charge": charge, "internal_cost": internal_cost,
            "est_seconds": r["est_seconds"], "note": r["note"],
        })
    out.sort(key=lambda x: (not x["available"], x["est_seconds"]))
    return {"data": out, "duration": duration, "quality": quality}


@router.get("/pricing")
async def get_pricing_api(user=Depends(get_current_user)):
    """读取当前生效定价（租户行 > 全局行 > settings 默认）。"""
    return {"data": await get_pricing(tenant_of(user))}


@router.put("/pricing")
async def put_pricing_api(payload: PricingIn, user=Depends(get_current_user)):
    """写入本租户定价覆盖（留空字段保持现值/默认）。"""
    await upsert_pricing(tenant_of(user), payload.model_dump(exclude_unset=True), user_id=user.id)
    return {"data": await get_pricing(tenant_of(user))}


@router.get("/dramas/{drama_id}/quote")
async def drama_quote(drama_id: int, quality: str = "draft",
                      episode: int | None = None, user=Depends(get_current_user)):
    """整剧批量报价：汇总全部镜头时长，按集拆分，逐模型估算整剧成本与串行耗时。

    本地通道按逐镜头分钟额度求和；云端按逐镜头秒数求和。est_total_seconds 为串行经验耗时，
    实际可并行；单价读取当前生效定价（模型梯度 > 基础单价 > settings 默认）。
    """
    tenant_id = tenant_of(user)
    pricing = await get_pricing(tenant_id)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        stmt = select(ProdShot).where(ProdShot.tenant_id == tenant_id, ProdShot.drama_id == drama_id)
        if episode is not None:
            stmt = stmt.where(ProdShot.episode == episode)
        shots = (await sess.execute(stmt.order_by(ProdShot.episode, ProdShot.seq))).scalars().all()

    def _mins(shots_) -> float:
        return round(sum(estimate_minutes(float(r.duration_sec or 0), quality, pricing) for r in shots_), 2)

    count = len(shots)
    total_dur = round(sum(float(r.duration_sec or 0) for r in shots), 1)
    total_minutes = _mins(shots)
    total_cloud_sec = round(sum(max(1.0, float(r.duration_sec or 0)) for r in shots), 2)

    # 按集拆分汇总
    by_ep: dict[int, list] = {}
    for r in shots:
        by_ep.setdefault(int(r.episode or 0), []).append(r)
    episodes = []
    for ep, rows in sorted(by_ep.items()):
        episodes.append({
            "episode": ep,
            "shot_count": len(rows),
            "total_duration": round(sum(float(x.duration_sec or 0) for x in rows), 1),
            "total_minutes": _mins(rows),
            "total_cloud_seconds": round(sum(max(1.0, float(x.duration_sec or 0)) for x in rows), 2),
        })

    import asyncio
    health = await asyncio.to_thread(provider_health)
    model_rows = model_registry.describe_models(health)
    models: list[dict] = []
    for r in model_rows:
        is_cloud = r["provider_kind"] == model_registry.P_API
        per_min, cloud_price, cloud_cost = rate_for_model(pricing, r["model_id"], quality, r["provider_kind"])
        if is_cloud:
            amount = total_cloud_sec
            meter = "cloud-seconds"
            charge = round(amount * cloud_price, 2)
            internal = round(amount * cloud_cost, 2)
        else:
            amount = total_minutes
            meter = "render-minutes"
            charge = round(amount * per_min, 2)
            internal = amount
        models.append({
            "model_id": r["model_id"], "label": r["label"], "vendor": r["vendor"],
            "modality": r["modality"], "available": r["available"], "reason": r["reason"],
            "meter": meter, "amount": amount, "charge": charge, "internal_cost": internal,
            "per_min": per_min, "cloud_price_per_sec": cloud_price,
            "est_seconds": r["est_seconds"], "est_total_seconds": r["est_seconds"] * count,
            "note": r["note"],
        })
    models.sort(key=lambda x: (not x["available"], x["est_total_seconds"]))
    return {
        "summary": {"shot_count": count, "total_duration": total_dur, "quality": quality,
                    "total_minutes": total_minutes, "total_cloud_seconds": total_cloud_sec},
        "by_episode": episodes,
        "data": models,
    }


@router.get("/dramas/{drama_id}/quote/export")
async def drama_quote_export(drama_id: int, quality: str = "draft", format: str = "csv",
                            user=Depends(get_current_user)):
    """导出报价单：CSV（可下载）或 JSON。

    列：集数 / 镜头数 / 时长(秒) / 计费分钟 / 云端秒数；模型对比段附单价与整剧金额。
    """
    import csv
    import io
    from datetime import datetime

    from fastapi.responses import Response

    tenant_id = tenant_of(user)
    pricing = await get_pricing(tenant_id)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        stmt = select(ProdShot).where(ProdShot.tenant_id == tenant_id, ProdShot.drama_id == drama_id)
        shots = (await sess.execute(stmt.order_by(ProdShot.episode, ProdShot.seq))).scalars().all()

    def _mins(rows) -> float:
        return round(sum(estimate_minutes(float(r.duration_sec or 0), quality, pricing) for r in rows), 2)

    by_ep: dict[int, list] = {}
    for r in shots:
        by_ep.setdefault(int(r.episode or 0), []).append(r)
    episodes = []
    for ep, rows in sorted(by_ep.items()):
        episodes.append({
            "episode": ep,
            "shot_count": len(rows),
            "total_duration": round(sum(float(x.duration_sec or 0) for x in rows), 1),
            "total_minutes": _mins(rows),
            "total_cloud_seconds": round(sum(max(1.0, float(x.duration_sec or 0)) for x in rows), 2),
        })

    import asyncio
    health = await asyncio.to_thread(provider_health)
    model_rows = model_registry.describe_models(health)
    models = []
    for r in model_rows:
        is_cloud = r["provider_kind"] == model_registry.P_API
        per_min, cloud_price, cloud_cost = rate_for_model(pricing, r["model_id"], quality, r["provider_kind"])
        total_cloud_sec = round(sum(max(1.0, float(r.duration_sec or 0)) for r in shots), 2)
        total_minutes = _mins(shots)
        if is_cloud:
            charge = round(total_cloud_sec * cloud_price, 2)
            internal = round(total_cloud_sec * cloud_cost, 2)
            meter, amount = "cloud-seconds", total_cloud_sec
        else:
            charge = round(total_minutes * per_min, 2)
            internal, meter, amount = total_minutes, "render-minutes", total_minutes
        models.append({"model_id": r["model_id"], "label": r["label"], "meter": meter,
                       "amount": amount, "charge": charge, "internal_cost": internal,
                       "per_min": per_min, "cloud_price_per_sec": cloud_price,
                       "est_total_seconds": r["est_seconds"] * len(shots)})

    if format.lower() == "json":
        return {"data": {"drama_id": drama_id, "drama_name": getattr(drama, "name", ""),
                         "quality": quality, "generated_at": datetime.now().isoformat(timespec="seconds"),
                         "by_episode": episodes, "models": models}}

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM 便于 Excel 识别 UTF-8
    w = csv.writer(buf)
    w.writerow([f"报价单：{getattr(drama, 'name', '')}（剧目#{drama_id}）", f"档位：{quality}",
                f"生成时间：{datetime.now().isoformat(timespec='seconds')}"])
    w.writerow([])
    w.writerow(["集数", "镜头数", "时长(秒)", "计费分钟", "云端秒数"])
    for e in episodes:
        w.writerow([e["episode"], e["shot_count"], e["total_duration"], e["total_minutes"], e["total_cloud_seconds"]])
    w.writerow([])
    w.writerow(["模型", "计量口径", "用量", "单价", "整剧金额", "内部成本", "串行耗时(秒)"])
    for m in models:
        unit = m["cloud_price_per_sec"] if m["meter"] == "cloud-seconds" else m["per_min"]
        w.writerow([m["label"], m["meter"], m["amount"], round(unit, 4),
                    m["charge"], m["internal_cost"], m["est_total_seconds"]])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=quote_{drama_id}.csv"},
    )


@router.get("/providers")
async def list_providers(user=Depends(get_current_user)):
    """谁能出片、为什么不能出片，运维要能一眼看到（而不是等任务失败）。

    provider_health 里有 4~6 秒的子进程探测（local 要 import torch/CUDA），
    必须丢线程池跑：同步跑在 async 端点里会把事件循环堵死，几十并发就整站超时。
    """
    import asyncio

    from src.core import volc_moderation
    from src.infer.voice import tts_health

    vision_ok, vision_why = volc_moderation.configured()
    if vision_ok:
        _, vbase, _, vmodel = volc_moderation._profile()
        mod = {"provider": volc_moderation.provider_name(), "configured": True, "detail": vmodel,
               "base": vbase}
    elif settings.MODERATION_API_BASE and settings.MODERATION_API_KEY:
        mod = {"provider": "http-gateway", "configured": True, "detail": settings.MODERATION_API_BASE}
    else:
        mod = {"provider": "none", "configured": False,
               "detail": "未配置审核模型，预审只做黑屏/纯色技术校验并记 unverified"}
    return {"provider": settings.MODEL_BACKEND or settings.VIDEO_PROVIDER,
            "model_backend": settings.MODEL_BACKEND,
            "health": await asyncio.to_thread(provider_health),
            "tts": await asyncio.to_thread(tts_health),
            "moderation": mod,
            "cost": {"draft_per_min": settings.SHOT_DRAFT_COST_PER_MIN,
                     "final_per_min": settings.SHOT_FINAL_COST_PER_MIN,
                     "max_duration": settings.SHOT_MAX_DURATION_SEC,
                     "cloud_price_per_sec": settings.CLOUD_PRICE_PER_SEC,
                     "cloud_cost_per_sec": settings.CLOUD_COST_PER_SEC,
                     "cloud_margin": round(1 - settings.CLOUD_COST_PER_SEC / settings.CLOUD_PRICE_PER_SEC, 3),
                     "cloud_min_purchase_sec": settings.CLOUD_MIN_PURCHASE_SEC,
                     "charged_by": {"local": "render-minutes", "api": "cloud-seconds"}}}


# ---------- 多轨时间轴 ----------
class TimelineIn(BaseModel):
    episode: int = 1
    config: dict = Field(default_factory=dict)


class TimelineExportIn(BaseModel):
    episode: int = 1


def _timeline_dict(tl: ProdTimeline) -> dict:
    return {"id": tl.id, "drama_id": tl.drama_id, "episode": tl.episode,
            "config": merge_timeline_config(tl.config), "status": tl.status,
            "task_id": tl.task_id, "output_url": tl.output_url,
            "duration": float(tl.duration or 0.0), "error": tl.last_error or "",
            "updated_at": tl.updated_at}


def _build_tracks(shots: list[ProdShot], cfg: dict) -> dict:
    """轨道预览：前端时间轴要直接画出每镜的起止和转场重叠。"""
    t = float(cfg["transition"].get("duration") or 0.0)
    sub_on = bool(cfg["subtitle"].get("enabled"))
    clips, subs, cursor = [], [], 0.0
    for i, s in enumerate(shots):
        dur = max(float(s.duration_sec or 0.0), 0.1)
        clips.append({"shot_id": s.id, "seq": s.seq, "episode": s.episode,
                      "start": round(cursor, 3), "duration": round(dur, 3),
                      "thumb": s.output_url, "status": s.status,
                      "text": (s.dialogue or s.title or "")})
        if sub_on and (s.dialogue or s.title):
            subs.append({"start": round(cursor, 3),
                         "end": round(cursor + dur - (t if i < len(shots) - 1 else 0.0), 3),
                         "text": s.dialogue or s.title})
        cursor += dur - (t if i < len(shots) - 1 else 0.0)
    bgm = cfg.get("bgm") or {}
    audio_tracks = cfg.get("audio_tracks") or []
    return {"clips": clips, "subtitles": subs,
            "audio": {"bgm": bgm.get("url", ""), "volume": bgm.get("volume", 0.3),
                      "tracks": audio_tracks},
            "total": round(cursor, 3), "transition": cfg["transition"]}


@router.get("/dramas/{drama_id}/timeline")
async def get_timeline(drama_id: int, episode: int = 1, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(ProdTimeline).where(
            ProdTimeline.tenant_id == tenant_id, ProdTimeline.drama_id == drama_id,
            ProdTimeline.episode == episode).order_by(desc(ProdTimeline.id)).limit(1))
        tl = res.scalars().first()
        cfg = merge_timeline_config(tl.config if tl else None)
        shots = list((await sess.execute(
            select(ProdShot).where(ProdShot.tenant_id == tenant_id, ProdShot.drama_id == drama_id,
                                   ProdShot.episode == episode)
            .order_by(ProdShot.seq, ProdShot.id))).scalars().all())
        base = _timeline_dict(tl) if tl else {"id": None, "drama_id": drama_id, "episode": episode,
                                              "config": cfg, "status": "draft", "task_id": None,
                                              "output_url": "", "duration": 0.0, "error": ""}
        base["tracks"] = _build_tracks(shots, cfg)
        return base


@router.put("/dramas/{drama_id}/timeline")
async def save_timeline(drama_id: int, payload: TimelineIn, user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    cfg = merge_timeline_config(payload.config)
    if cfg["size"] not in ("1080x1920", "720x1280", "1920x1080"):
        raise HTTPException(status_code=400, detail="size 仅支持 1080x1920 / 720x1280 / 1920x1080")
    if not (0 <= float(cfg["transition"].get("duration") or 0) <= 2.0):
        raise HTTPException(status_code=400, detail="转场时长需在 0~2 秒之间")
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(ProdTimeline).where(
            ProdTimeline.tenant_id == tenant_id, ProdTimeline.drama_id == drama_id,
            ProdTimeline.episode == payload.episode).order_by(desc(ProdTimeline.id)).limit(1))
        tl = res.scalars().first()
        if not tl:
            tl = ProdTimeline(tenant_id=tenant_id, drama_id=drama_id, episode=payload.episode,
                              config=cfg, status="draft")
            sess.add(tl)
        else:
            tl.config = cfg
            if tl.status in ("ready", "failed"):
                tl.status = "draft"
        await sess.commit()
        await sess.refresh(tl)
        shots = list((await sess.execute(
            select(ProdShot).where(ProdShot.tenant_id == tenant_id, ProdShot.drama_id == drama_id,
                                   ProdShot.episode == payload.episode)
            .order_by(ProdShot.seq, ProdShot.id))).scalars().all())
        out = _timeline_dict(tl)
        out["tracks"] = _build_tracks(shots, cfg)
        return out


@router.post("/dramas/{drama_id}/timeline/export")
async def export_timeline_api(drama_id: int, payload: TimelineExportIn, user=Depends(get_current_user)):
    """导出成片：预扣额度 → 入队 → 返回 task_id 给前端轮询。"""
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        drama = await sess.get(Drama, drama_id)
        if not drama or (drama.tenant_id is not None and int(drama.tenant_id) != int(tenant_id)):
            raise HTTPException(status_code=404, detail="剧目不存在")
        res = await sess.execute(select(ProdTimeline).where(
            ProdTimeline.tenant_id == tenant_id, ProdTimeline.drama_id == drama_id,
            ProdTimeline.episode == payload.episode).order_by(desc(ProdTimeline.id)).limit(1))
        tl = res.scalars().first()
        if tl and tl.status in ("queued", "exporting"):
            raise HTTPException(status_code=409, detail="该集正在导出，请等待完成")
        shots = list((await sess.execute(
            select(ProdShot).where(ProdShot.tenant_id == tenant_id, ProdShot.drama_id == drama_id,
                                   ProdShot.episode == payload.episode,
                                   ProdShot.output_url != "").order_by(ProdShot.seq, ProdShot.id))).scalars().all())
        if not shots:
            raise HTTPException(status_code=400, detail="该集没有已出片的分镜，先去出片")
        cfg = merge_timeline_config(tl.config if tl else None)
        t = float(cfg["transition"].get("duration") or 0.0)
        total = sum(max(float(s.duration_sec or 0.0), 0.1) for s in shots) - t * (len(shots) - 1)
        minutes = max(0.05, round(max(total, 0.1) / 60.0 * settings.TIMELINE_EXPORT_COST_PER_MIN, 2))

        if not tl:
            tl = ProdTimeline(tenant_id=tenant_id, drama_id=drama_id, episode=payload.episode,
                              config=cfg, status="draft")
            sess.add(tl)
            await sess.flush()

    task_id = f"tl_{drama_id}_{payload.episode}_{uuid.uuid4().hex[:8]}"
    try:
        await reserve_render_minutes(tenant_id, task_id, minutes, "多轨时间轴导出")
    except QuotaError as exc:
        raise HTTPException(status_code=402, detail={"code": "quota_insufficient", "message": str(exc),
                                                     "need_minutes": minutes}) from exc

    export_timeline.delay(tl.id, task_id, tenant_id, minutes)
    async with AsyncSessionLocal() as sess:
        row = await sess.get(ProdTimeline, tl.id)
        row.status = "queued"
        row.task_id = task_id
        row.last_error = ""
        await sess.commit()
        return {"timeline_id": tl.id, "task_id": task_id, "status": "queued",
                "episode": row.episode, "estimate_minutes": minutes,
                "estimate_duration": round(total, 2), "shots": len(shots)}
