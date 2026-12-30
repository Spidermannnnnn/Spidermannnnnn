from __future__ import annotations
import os, asyncio
from pathlib import Path
from src.config import WATERMARK_TEXT, WATERMARK_TAG
try:
    from .video_watermark import WatermarkError, probe_video
except Exception:                       # 万一 probe_video 签名不一样, 兜个底
    class WatermarkError(RuntimeError): pass
    async def probe_video(p: str):
        return 1280, 720

async def _run(cmd):
    p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await p.communicate()
    return p.returncode, out.decode(errors="ignore")[-800:]

def _font() -> str:
    return os.getenv("WM_FONT", "C\\:/Windows/Fonts/msyh.ttc")

def _build_filter(w: int, h: int, text: str) -> str:
    fs  = max(18, int(min(w, h) * 0.045))
    fs2 = max(14, int(fs * 0.78))
    t = text.replace("'", "").replace(":", "\\:").replace("%", "\\%")
    f = _font()
    return (f"drawtext=text='{t}':fontfile='{f}':fontsize={fs}:fontcolor=white@0.72:"
            f"x=w-tw-{max(12,fs//2)}:y=h-th-{max(12,fs//2)},"
            f"drawtext=text='AI生成':fontfile='{f}':fontsize={fs2}:fontcolor=white@0.55:"
            f"x={max(12,fs//2)}:y={max(12,fs//2)}")

async def burn_watermark(src: Path, dst: Path, *, text: str | None = None, tenant: str = "") -> Path:
    """★ 唯一 mp4 落盘出口: 盖完显式+隐式标识才准出门, 失败就抛, 不放裸片"""
    text = text if text is not None else WATERMARK_TEXT.format(tenant=tenant or "-")
    w, h = await probe_video(str(src))
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".wm.part.mp4")
    rc, err = await _run(["ffmpeg", "-y", "-i", str(src), "-vf", _build_filter(w, h, text),
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy",
                          "-metadata", f"comment=AI_GENERATED;tenant={tenant};tag={WATERMARK_TAG}",
                          "-metadata", "ai_generated=1", str(tmp)])
    if rc != 0 or not tmp.exists() or tmp.stat().st_size < 1024:
        raise WatermarkError(f"水印烧录失败 rc={rc} {err}")
    tmp.replace(dst)
    return dst


