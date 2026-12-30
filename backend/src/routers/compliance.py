"""成片合规导出：给剧目成片叠加「AI 生成」标识

流程：定位源视频（成片 URL 或本地文件）→ 下载/校验 → ffmpeg 叠标 → 存 MinIO → 返回新地址。
可选把新地址回写成片的 `final_video_url`，并在合规备注里留一条处理记录。

接口：
POST /api/v1/compliance/watermark          单个剧目叠标
POST /api/v1/compliance/watermark/batch    批量叠标（最多 10 部）
GET  /api/v1/compliance/watermark/check    ffmpeg / 字体 / MinIO 环境自检
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from src.config import settings
from src.core.auth import get_current_user
from src.core.storage import LOCAL_BASE_URL, fetch_object_to, parse_object_ref, save_local_file
from src.core.video_watermark import (
    POSITIONS,
    WatermarkError,
    apply_watermark,
    ffmpeg_bin,
    pick_font,
    probe_video,
)
from src.db.database import AsyncSessionLocal
from src.models.drama import Drama

router = APIRouter(prefix="/api/v1/compliance", tags=["合规导出"])

MAX_DOWNLOAD_BYTES = 500 * 1024 * 1024   # 单文件上限 500MB，防误传超大素材
TMP_ROOT = Path(tempfile.gettempdir()) / "dh_saas_watermark"


class WatermarkReq(BaseModel):
    drama_id: int
    source: str | None = None      # 可覆盖：本地绝对路径或 http(s) 直链
    position: str = "bottom_right"
    text: str | None = None        # 默认取剧目的 ai_label_text
    apply: bool = False            # 是否回写成片地址
    fontsize: int | None = None
    opacity: float = 0.92


class BatchWatermarkReq(BaseModel):
    drama_ids: list[int]
    position: str = "bottom_right"
    apply: bool = False


def _is_url(s: str) -> bool:
    return bool(re.match(r"^https?://", s or "", re.IGNORECASE))


async def _resolve_source(drama: Drama, source: str | None, work_dir: Path) -> tuple[str, str]:
    """返回 (本地路径, 来源类型：local / minio / remote / uploads)。"""
    src = (source or drama.final_video_url or "").strip()
    if not src:
        raise HTTPException(status_code=400, detail="该剧目没有成片地址，请先上传/填写 final_video_url")

    # 1) 本站存储地址（/storage/<bucket>/<key>、MinIO 直链）：用客户端直接取对象
    if parse_object_ref(src):
        work_dir.mkdir(parents=True, exist_ok=True)
        ext = os.path.splitext(src)[1] or ".mp4"
        local = work_dir / f"source{ext}"
        if fetch_object_to(src, local) and local.exists() and local.stat().st_size > 0:
            return str(local), "minio"
        raise HTTPException(
            status_code=400,
            detail=f"无法从 MinIO 读取成片：{src}（检查 MinIO 是否在线 / 桶策略）",
        )

    # 2) 本地兜底存储暴露的 /uploads/<subdir>/<file>
    if src.startswith(LOCAL_BASE_URL + "/"):
        from src.core.storage import LOCAL_DIR
        local = LOCAL_DIR / src[len(LOCAL_BASE_URL) + 1:]
        if local.exists():
            return str(local), "uploads"
        raise HTTPException(status_code=400, detail=f"本地上传目录里找不到成片：{src}")

    if _is_url(src):
        work_dir.mkdir(parents=True, exist_ok=True)
        # 用扩展名兜底：URL 无后缀时按 mp4 保存
        ext = os.path.splitext(httpx.URL(src).path)[1] or ".mp4"
        local = work_dir / f"source{ext}"
        size = 0
        try:
            with httpx.stream("GET", src, timeout=httpx.Timeout(20.0, read=120.0), follow_redirects=True) as r:
                if r.status_code != 200:
                    raise HTTPException(status_code=502, detail=f"下载成片失败 HTTP {r.status_code}")
                with open(local, "wb") as f:
                    for chunk in r.iter_bytes(1024 * 256):
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_BYTES:
                            raise HTTPException(status_code=413, detail="成片超过 500MB，请先在本地压缩")
                        f.write(chunk)
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"下载成片失败：{exc}") from exc
        return str(local), "remote"

    # 3) 本地绝对路径：只接受存在的文件
    local_path = Path(src)
    if not local_path.exists():
        raise HTTPException(status_code=400, detail=f"本地成片不存在：{src}")
    return str(local_path), "local"


def _do_watermark(drama: Drama, src_local: str, work_dir: Path, position: str,
                  text: str | None, fontsize: int | None, opacity: float) -> dict:
    label = (text or drama.ai_label_text or "本剧由AI生成").strip()
    if not label:
        raise HTTPException(status_code=400, detail="标识文案为空，且该剧目未设置 ai_label_text")
    if position not in POSITIONS:
        raise HTTPException(status_code=400, detail=f"position 只能是 {list(POSITIONS)}")

    work_dir.mkdir(parents=True, exist_ok=True)
    stem = f"drama{drama.id}_{int(time.time())}"
    dst = work_dir / f"{stem}_ai.mp4"
    try:
        res = apply_watermark(src_local, str(dst), text=label, position=position,
                             fontsize=fontsize, opacity=opacity)
    except WatermarkError as exc:
        raise HTTPException(status_code=500, detail=f"叠标失败：{exc}") from exc

    saved = save_local_file(dst, subdir="watermark", content_type="video/mp4")
    return {
        "url": saved["url"],
        "bucket": saved["bucket"],
        "file_key": saved["file_key"],
        "width": res.width,
        "height": res.height,
        "duration": round(res.duration, 2),
        "text": res.text,
        "position": res.position,
        "font_file": res.font_file,
        "local_path": res.output_path,
        "size_bytes": os.path.getsize(res.output_path),
    }


@router.get("/watermark/check")
async def watermark_env_check(user=Depends(get_current_user)):
    """环境自检：叠标依赖 ffmpeg、中文字体、可写的临时目录。"""
    info: dict = {"ok": True, "ffmpeg": None, "font": None, "tmp_dir": str(TMP_ROOT)}
    try:
        info["ffmpeg"] = ffmpeg_bin()
    except WatermarkError as exc:
        info["ok"] = False
        info["ffmpeg_error"] = str(exc)
    try:
        info["font"] = pick_font()
    except WatermarkError as exc:
        info["ok"] = False
        info["font_error"] = str(exc)
    try:
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        info["tmp_writable"] = True
    except Exception as exc:  # noqa: BLE001
        info["ok"] = False
        info["tmp_writable"] = False
        info["tmp_error"] = str(exc)
    return info


@router.post("/watermark")
async def watermark_one(req: WatermarkReq, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as db:
        drama = await db.scalar(select(Drama).where(Drama.id == req.drama_id))
        if not drama:
            raise HTTPException(status_code=404, detail="剧目不存在")

        work_dir = TMP_ROOT / f"drama_{drama.id}_{int(time.time())}"
        try:
            src_raw = (req.source or drama.final_video_url or "").strip()
            src_local, src_type = await _resolve_source(drama, req.source, work_dir)
            data = _do_watermark(drama, src_local, work_dir, req.position, req.text,
                                 req.fontsize, req.opacity)
            # 源本身就是本系统叠标产物时提示：同位置再叠会出现文字重影
            ref = parse_object_ref(src_raw)
            if ref and ref[1].startswith("watermark/"):
                data["warning"] = "该成片已是叠标产物，同位置重复叠标会出现文字重影，建议换位置或改用原始成片"

            if req.apply:
                old_url = drama.final_video_url
                drama.final_video_url = data["url"]
                note = f"[{time.strftime('%Y-%m-%d %H:%M')}] 已叠 AI 标识（{data['text']}），成片地址更新"
                drama.compliance_note = ((drama.compliance_note or "").rstrip() + "\n" + note).strip()
                await db.commit()
                data["applied"] = True
                data["old_url"] = old_url
            else:
                data["applied"] = False
            data["source_type"] = src_type
            data["drama_id"] = drama.id
            return data
        finally:
            # 只清理下载的源文件，保留输出供人工核对/回写
            if work_dir.exists():
                for f in work_dir.glob("source.*"):
                    try:
                        f.unlink()
                    except OSError:
                        pass


@router.post("/watermark/batch")
async def watermark_batch(req: BatchWatermarkReq, user=Depends(get_current_user)):
    """批量叠标，最多 10 部；单部失败不影响其余，逐项返回结果。"""
    if not req.drama_ids:
        raise HTTPException(status_code=400, detail="drama_ids 不能为空")
    if len(req.drama_ids) > 10:
        raise HTTPException(status_code=400, detail="单次批量最多 10 部，避免一次处理太久")

    results = []
    async with AsyncSessionLocal() as db:
        for did in req.drama_ids:
            drama = await db.scalar(select(Drama).where(Drama.id == did))
            if not drama:
                results.append({"drama_id": did, "ok": False, "error": "剧目不存在"})
                continue
            work_dir = TMP_ROOT / f"drama_{did}_{int(time.time())}"
            try:
                src_local, src_type = await _resolve_source(drama, None, work_dir)
                data = _do_watermark(drama, src_local, work_dir, req.position, None, None, 0.92)
                if req.apply:
                    drama.final_video_url = data["url"]
                    note = f"[{time.strftime('%Y-%m-%d %H:%M')}] 批量叠 AI 标识，成片地址更新"
                    drama.compliance_note = ((drama.compliance_note or "").rstrip() + "\n" + note).strip()
                    await db.commit()
                results.append({"drama_id": did, "ok": True, "url": data["url"],
                                "text": data["text"], "source_type": src_type,
                                "applied": req.apply})
            except HTTPException as exc:
                results.append({"drama_id": did, "ok": False, "error": str(exc.detail)})
            except Exception as exc:  # noqa: BLE001
                results.append({"drama_id": did, "ok": False, "error": str(exc)})
            finally:
                if work_dir.exists():
                    for f in work_dir.glob("source.*"):
                        try:
                            f.unlink()
                        except OSError:
                            pass

    return {"total": len(results), "success": sum(1 for r in results if r["ok"]), "results": results,
            "strict_mode": bool(settings.COMPLIANCE_STRICT)}
