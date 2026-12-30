"""分镜渲染任务：一次任务只产出一条镜头。

和整剧渲染（drama_render_task）的区别：
  - 镜头级重跑：只重跑这一条，不整剧重来（对标「局部重拍」）
  - 样片/成片两档：draft 出低分样片先看效果，final 才花大钱
  - 计费按镜头实际用量结算，失败退回
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import datetime

from celery import shared_task
from sqlalchemy import select

from src.core.celery_app import celery  # noqa: F401 —— 绑定默认 app
from src.core.billing import (METER_CLOUD, METER_MINUTES, release_for_meter,
                              settle_for_meter)
from src.core.storage import save_local_file
from src.core.task_events import publish_task_event
from src.core.video_provider import ProviderUnavailable, resolve_provider
from src.core.webhook import dispatch as webhook_dispatch
from src.db.database import AsyncSessionLocal
from src.models.production import ProdAsset, ProdShot

logger = logging.getLogger(__name__)


@shared_task
def render_prod_shot(shot_id: int, task_id: str, tenant_id: int, minutes: float,
                     quality: str = "draft", provider: str = "auto",
                     meter: str = METER_MINUTES, model_id: str | None = None) -> None:
    """meter：minutes=本地按分钟额度；cloud=云端按秒额度。入参与预扣口径一致。"""
    asyncio.run(_run_with_clean_engine(shot_id, task_id, tenant_id, minutes, quality,
                                       provider, meter, model_id))


async def _run_with_clean_engine(shot_id: int, task_id: str, tenant_id: int, minutes: float,
                                 quality: str, provider: str, meter: str,
                                 model_id: str | None = None) -> None:
    """每个 Celery 任务一个全新事件循环，结束必须销毁 asyncpg 连接池。

    不销毁的话第二个任务就会卡在 `'NoneType' object has no attribute 'send'`
    （连接绑在上一个已关闭的 loop 上），这是本项目踩过的真坑。
    """
    try:
        await _run(shot_id, task_id, tenant_id, minutes, quality, provider, meter, model_id)
    finally:
        from src.db.database import engine

        await engine.dispose()


def _build_prompt(shot: ProdShot, assets: list[ProdAsset]) -> str:
    """把角色资产拼进提示词：生成端不认「角色 id」，只认描述。"""
    parts = [shot.prompt or ""]
    for a in assets:
        bits = [f"{a.kind}:{a.name}"]
        if a.description:
            bits.append(a.description)
        if a.meta and isinstance(a.meta, dict):
            for key in ("appearance", "outfit", "style"):
                if a.meta.get(key):
                    bits.append(str(a.meta[key]))
        # 一致性种子：同角色跨镜头复用同一 seed，提示生成端锁定外观
        if a.seed:
            bits.append(f"一致性种子 {a.seed}，保持角色外观/脸型/发型与参考图一致")
        parts.append("；".join(bits))
    # 灯光预设：主光位/轮廓光/预设名
    lighting = shot.lighting if isinstance(shot.lighting, dict) else {}
    light_bits = [lighting.get("preset"), lighting.get("key"), lighting.get("rim")]
    light_bits = [str(x) for x in light_bits if x]
    if light_bits:
        parts.append("灯光：" + "，".join(light_bits))
    # 画面推演：关键帧前后补画面的方向提示
    extend = shot.extend if isinstance(shot.extend, dict) else {}
    if extend.get("direction"):
        parts.append(f"画面推演方向：{extend['direction']}")
    if shot.aspect:
        parts.append(f"画幅 {shot.aspect}")
    return "\n".join(p for p in parts if p)


def _asset_refs(a: ProdAsset) -> list[str]:
    """取资产参考图：优先结构化三视图（正/侧/背/表情），回退扁平 ref_images，去重保序。"""
    refs: list[str] = []
    views = a.views if isinstance(a.views, dict) else {}
    for key in ("front", "side", "back"):
        url = views.get(key)
        if url:
            refs.append(str(url))
    expr = views.get("expression") or []
    if isinstance(expr, list):
        refs += [str(e.get("url") or "") if isinstance(e, dict) else str(e)
                 for e in expr if e]
        refs = [u for u in refs if u]
    if not refs:
        refs = [str(u) for u in (a.ref_images or []) if u]
    seen, out = set(), []
    for u in refs:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


async def _run(shot_id: int, task_id: str, tenant_id: int, minutes: float,
               quality: str, provider: str, meter: str = METER_MINUTES,
               model_id: str | None = None) -> None:
    async with AsyncSessionLocal() as sess:
        shot = await sess.get(ProdShot, shot_id)
        if not shot:
            logger.warning("[shot] 任务对应的镜头不存在: %s", shot_id)
            return
        shot.status = "generating"
        shot.task_id = task_id
        shot.quality = quality
        shot.last_error = ""
        await sess.commit()

        asset_ids = list(shot.character_ids or [])
        if shot.scene_id:
            asset_ids.append(shot.scene_id)
        assets: list[ProdAsset] = []
        if asset_ids:
            res = await sess.execute(select(ProdAsset).where(ProdAsset.id.in_(asset_ids)))
            assets = list(res.scalars().all())
        prompt = _build_prompt(shot, assets)
        duration = float(shot.duration_sec or 5.0)
        aspect = shot.aspect or "9:16"
        dialogue = (shot.dialogue or "").strip()
        voice = shot.voice_id or next(
            (a.voice_id for a in assets if a.kind == "character" and a.voice_id), None
        )
        name = f"{shot.title or '镜头'} #{shot.seq}"

    await _emit(task_id, tenant_id, "running", 10.0, name)

    try:
        prov = resolve_provider(provider)
        refs = [r for a in assets for r in _asset_refs(a)]
        if shot.replay_url:
            refs.append(shot.replay_url)
        result = await asyncio.to_thread(
            prov.generate,
            prompt=prompt, duration=duration, aspect=aspect,
            quality=quality, refs=refs,
            shot_id=shot_id, dialogue=dialogue, voice_id=voice,
            model_id=model_id,
        )

        await _emit(task_id, tenant_id, "running", 60.0, name)

        # 成片才叠 AI 标识：样片是内部预览，叠标会拖慢试错节奏
        if quality == "final":
            try:
                from src.core.video_watermark import watermark_after_render

                result.path = await asyncio.to_thread(watermark_after_render, result.path, task_id)
            except Exception as exc:  # noqa: BLE001 —— 叠标失败不能把片子扔掉
                logger.warning("[shot] AI 标识叠加失败，保留未叠标版本: %s", exc)

        saved = await asyncio.to_thread(save_local_file, result.path, "shots", "video/mp4")

        # 产物验真: 合成样片/占位母片一律不交付、不扣费(闸门在扣费之前)
        from src.core.artifact_guard import assert_deliverable, PlaceholderArtifact
        try:
            await asyncio.to_thread(assert_deliverable, result, result.path)
        except PlaceholderArtifact as _pa:
            logger.error("[shot] 产物验真未通过, 拒绝交付且不扣费: %s", _pa)
            async with AsyncSessionLocal() as s3:
                sh = await s3.get(ProdShot, shot_id)
                if sh:
                    sh.status = "failed"
                    sh.last_error = ("产物验真未通过(合成样片/占位片), 已拒绝交付并跳过扣费: "
                                     + str(_pa))[:500]
                    await s3.commit()
            await _emit(task_id, tenant_id, "failed", 0.0, f"{name}：产物验真未通过")
            raise RuntimeError(str(_pa))

        await settle_for_meter(tenant_id, task_id, meter, minutes,
                               f"分镜{'云端' if meter == METER_CLOUD else ''}渲染：{name}")

        async with AsyncSessionLocal() as sess:
            s = await sess.get(ProdShot, shot_id)
            s.status = "ready"
            s.provider = result.provider
            s.output_url = saved["url"]
            s.sha256 = saved.get("sha256")
            s.file_size = saved.get("file_size")
            s.version = int(s.version or 0) + 1
            s.last_error = ""
            await sess.commit()
            version = s.version

        await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="success",
                                 progress=100.0, name=name, output_path=saved["url"],
                                 finished_at=datetime.utcnow())
        await webhook_dispatch(tenant_id, "shot.ready", {
            "shot_id": shot_id, "drama_id": shot.drama_id, "episode": shot.episode,
            "seq": shot.seq, "title": shot.title, "status": "ready",
            "output_url": saved["url"], "version": version,
            "provider": result.provider, "model_id": model_id,
        })
        logger.info("[shot] 完成 shot=%s provider=%s v=%s url=%s", shot_id, result.provider, version, saved["url"])

    except Exception as exc:  # noqa: BLE001
        async with AsyncSessionLocal() as sess:
            s = await sess.get(ProdShot, shot_id)
            if s:
                s.status = "failed"
                s.last_error = str(exc)[:500]
                await sess.commit()
        with contextlib.suppress(Exception):
            await release_for_meter(tenant_id, task_id, meter, f"分镜失败退还：{str(exc)[:80]}")
        with contextlib.suppress(Exception):
            await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="failed",
                                     progress=0.0, name=name, error_msg=str(exc)[:200],
                                     finished_at=datetime.utcnow())
        with contextlib.suppress(Exception):
            await webhook_dispatch(tenant_id, "shot.failed", {
                "shot_id": shot_id, "drama_id": getattr(s, "drama_id", None),
                "episode": getattr(s, "episode", None), "seq": getattr(s, "seq", None),
                "title": getattr(s, "title", name), "status": "failed",
                "error": str(exc)[:300],
            })
        if isinstance(exc, ProviderUnavailable):
            logger.warning("[shot] provider 不可用: %s", exc)
            return
        raise


async def _emit(task_id: str, tenant_id: int, status: str, progress: float, name: str) -> None:
    with contextlib.suppress(Exception):
        await publish_task_event(task_id=task_id, tenant_id=tenant_id, status=status,
                                 progress=progress, name=name)
