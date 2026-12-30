"""多轨时间轴导出任务：分镜 → 转场 → 字幕 → 配乐 → 成片。

计费口径：按成片时长的「导出分钟」折算（1.0 分钟额度 / 成片分钟），
和渲染分钟分开，因为导出是 CPU 密集，不占 GPU 额度。
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import tempfile
from datetime import datetime
from pathlib import Path

from celery import shared_task
from sqlalchemy import select

from src.core.billing import release_render_minutes, settle_render_minutes
from src.core.celery_app import celery  # noqa: F401
from src.core.storage import fetch_object_to, save_local_file
from src.core.task_events import publish_task_event
from src.core.timeline_compose import build_srt, compose, merge_config
from src.db.database import AsyncSessionLocal
from src.models.production import ProdShot, ProdTimeline

logger = logging.getLogger(__name__)


@shared_task
def export_timeline(timeline_id: int, task_id: str, tenant_id: int, minutes: float) -> None:
    asyncio.run(_run_with_clean_engine(timeline_id, task_id, tenant_id, minutes))


async def _run_with_clean_engine(timeline_id: int, task_id: str, tenant_id: int, minutes: float) -> None:
    try:
        await _run(timeline_id, task_id, tenant_id, minutes)
    finally:
        from src.db.database import engine

        await engine.dispose()


def _fetch(url: str, dest: Path) -> bool:
    if not url:
        return False
    src = Path(url)
    if src.exists():
        import shutil

        shutil.copyfile(src, dest)
        return True
    if fetch_object_to(url, dest):
        return True
    if url.startswith(("http://", "https://")):
        try:
            import httpx

            with httpx.Client(timeout=120, follow_redirects=True) as c:
                r = c.get(url)
                r.raise_for_status()
                dest.write_bytes(r.content)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("[timeline] 素材下载失败 %s: %s", url[:80], exc)
    return False


def _prepare_tracks(cfg: dict, work: Path) -> list[dict]:
    """下载并归一化多轨音频；旧单条 bgm 兜底并入第一轨。下载失败的轨跳过不阻断导出。"""
    raw = list(cfg.get("audio_tracks") or [])
    bgm = cfg.get("bgm") or {}
    if bgm.get("url") and not any(x.get("type") == "bgm" for x in raw):
        raw.append({"type": "bgm", "url": bgm["url"], "volume": bgm.get("volume", 0.3)})

    tracks: list[dict] = []
    for i, tr in enumerate(raw):
        url = (tr.get("url") or "").strip()
        if not url:
            continue
        dst = work / f"tr{i}{Path(url).suffix or '.mp3'}"
        if not _fetch(url, dst):
            logger.warning("[timeline] 音轨素材获取失败，跳过: %s", url[:80])
            continue
        tracks.append({
            "path": str(dst),
            "type": tr.get("type") or "bgm",
            "volume": tr.get("volume", 0.3),
            "start": float(tr.get("start") or 0.0),
            "end": float(tr.get("end") or 0.0),
            "fade_in": float(tr.get("fade_in") or 0.0),
            "fade_out": float(tr.get("fade_out") or 0.0),
            "loop": bool(tr.get("loop", True)),
        })
    return tracks


async def _run(timeline_id: int, task_id: str, tenant_id: int, minutes: float) -> None:
    async with AsyncSessionLocal() as sess:
        tl = await sess.get(ProdTimeline, timeline_id)
        if not tl:
            logger.warning("[timeline] 时间轴不存在: %s", timeline_id)
            return
        tl.status = "exporting"
        tl.task_id = task_id
        tl.last_error = ""
        await sess.commit()
        cfg = merge_config(tl.config)
        drama_id, episode = tl.drama_id, tl.episode

        res = await sess.execute(
            select(ProdShot).where(ProdShot.drama_id == drama_id, ProdShot.episode == episode,
                                   ProdShot.tenant_id == tenant_id,
                                   ProdShot.output_url != "")
            .order_by(ProdShot.seq, ProdShot.id)
        )
        shots = list(res.scalars().all())

    name = f"第{episode}集成片"
    await _emit(task_id, tenant_id, "running", 10.0, name)

    try:
        if not shots:
            raise RuntimeError("该集没有已出片的分镜，无法导出")

        work = Path(tempfile.mkdtemp(prefix="tl_export_"))
        clips: list[Path] = []
        for i, s in enumerate(shots):
            dst = work / f"clip{i}.mp4"
            if not _fetch(s.output_url, dst):
                raise RuntimeError(f"镜头 #{s.seq} 素材无法获取：{s.output_url[:80]}")
            clips.append(dst)

        await _emit(task_id, tenant_id, "running", 30.0, name)

        # 字幕时间轴：转场是重叠的，下一镜的起点要减去重叠时长
        t = float(cfg["transition"].get("duration") or 0.0)
        entries, acc = [], 0.0
        for idx, s in enumerate(shots):
            dur = max(float(s.duration_sec or 5.0), 1.0)
            text = (s.dialogue or "").strip() or (s.title or "").strip()
            if cfg["subtitle"].get("enabled") and text:
                entries.append((acc, acc + dur - (t if idx < len(shots) - 1 else 0.0), text))
            acc += dur - t if idx < len(shots) - 1 else dur

        srt = None
        if entries:
            srt = build_srt(entries, work / "sub.srt")

        tracks = _prepare_tracks(cfg, work)

        out = work / "final.mp4"
        result = await asyncio.to_thread(
            compose,
            clips, out,
            size=cfg.get("size") or "1080x1920",
            fps=int(cfg.get("fps") or 30),
            transition=cfg["transition"].get("type") or "fade",
            transition_dur=t,
            srt_path=srt,
            subtitle_cfg=cfg["subtitle"],
            audio_tracks=tracks,
        )

        await _emit(task_id, tenant_id, "running", 80.0, name)
        saved = await asyncio.to_thread(save_local_file, str(out), "timeline", "video/mp4")

        await settle_render_minutes(tenant_id, task_id, minutes, f"成片导出：{name}")

        async with AsyncSessionLocal() as sess:
            row = await sess.get(ProdTimeline, timeline_id)
            row.status = "ready"
            row.output_url = saved["url"]
            row.sha256 = saved.get("sha256")
            row.file_size = saved.get("file_size")
            row.version = int(row.version or 0) + 1
            row.duration = float(result.get("duration") or 0.0)
            row.last_error = ""
            await sess.commit()

        await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="success",
                                 progress=100.0, name=name, output_path=saved["url"],
                                 finished_at=datetime.utcnow())
        logger.info("[timeline] 成片完成 %s duration=%.2fs -> %s",
                    timeline_id, result.get("duration") or 0, saved["url"])

    except Exception as exc:  # noqa: BLE001
        async with AsyncSessionLocal() as sess:
            row = await sess.get(ProdTimeline, timeline_id)
            if row:
                row.status = "failed"
                row.last_error = str(exc)[:500]
                await sess.commit()
        with contextlib.suppress(Exception):
            await release_render_minutes(tenant_id, task_id, f"成片导出失败退还：{str(exc)[:80]}")
        with contextlib.suppress(Exception):
            await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="failed",
                                     progress=0.0, name=name, error_msg=str(exc)[:200],
                                     finished_at=datetime.utcnow())
        logger.exception("[timeline] 导出失败: %s", exc)
        raise


async def _emit(task_id: str, tenant_id: int, status: str, progress: float, name: str) -> None:
    with contextlib.suppress(Exception):
        await publish_task_event(task_id=task_id, tenant_id=tenant_id, status=status,
                                 progress=progress, name=name)
