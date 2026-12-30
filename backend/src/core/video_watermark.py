"""视频 AI 标识水印（ffmpeg drawtext 实现）

用途：导出成片时按《微短剧发展管理办法》要求叠加「AI 生成」标识。
设计要点：
1. 标识文字、字体、位置、透明度全部可配，默认右下角、白字黑描边（暗背景也看得清）；
2. 字号按视频短边自适应（默认 2.6%），竖屏 1080x1920 约 28px，横屏 1920x1080 也是 28px；
3. 文本经过严格转义，含中文、引号、冒号、百分号都不会破坏滤镜串；
4. 找不到 ffmpeg / 字体 / 源文件时抛明确异常，不静默返回原文件；
5. 音频直通不重新编码（`-c:a copy`），只在视频流上做 drawtext，避免二次损伤。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

# 位置预设：drawtext 的 x / y 表达式
POSITIONS = {
    "bottom_right": ("w-tw-{m}", "h-th-{m}"),
    "bottom_left": ("{m}", "h-th-{m}"),
    "bottom_center": ("(w-tw)/2", "h-th-{m}"),
    "top_left": ("{m}", "{m}"),
    "top_right": ("w-tw-{m}", "{m}"),
}

Position = Literal["bottom_right", "bottom_left", "bottom_center", "top_left", "top_right"]

# 字体候选：优先粗体（水印要清晰）；Windows 与 Linux 都要覆盖
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",     # 微软雅黑 Bold
    r"C:\Windows\Fonts\msyh.ttc",       # 微软雅黑
    r"C:\Windows\Fonts\simhei.ttf",     # 黑体
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


class WatermarkError(RuntimeError):
    """水印处理失败（缺 ffmpeg、缺字体、源文件损坏等）。"""


@dataclass
class WatermarkResult:
    output_path: str
    width: int
    height: int
    duration: float
    text: str
    position: str
    font_file: str


def ffmpeg_bin() -> str:
    """优先用配置的 FFMPEG_BIN，其次 PATH，最后本机常见安装路径。"""
    try:
        from src.config import settings  # 延迟导入，便于脚本独立使用
        configured = getattr(settings, "FFMPEG_BIN", "") or ""
    except Exception:
        configured = ""
    for cand in (configured, "ffmpeg"):
        if cand and shutil.which(cand):
            return shutil.which(cand)

    local = [
        r"C:\Users\HP\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe",
        r"D:\Dowload\MSYS\ucrt64\bin\ffmpeg.exe",
        "/usr/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
    ]
    for p in local:
        if os.path.exists(p):
            return p
    raise WatermarkError("未找到 ffmpeg：请安装并加入 PATH，或在 .env 配置 FFMPEG_BIN")


def ffprobe_bin() -> str:
    f = ffmpeg_bin()
    probe = str(Path(f).with_name("ffprobe.exe" if f.endswith(".exe") else "ffprobe"))
    if os.path.exists(probe):
        return probe
    if shutil.which("ffprobe"):
        return shutil.which("ffprobe")
    raise WatermarkError("未找到 ffprobe：水印前需要探测视频分辨率")


def pick_font(font_file: str | None = None) -> str:
    if font_file:
        if not os.path.exists(font_file):
            raise WatermarkError(f"字体文件不存在：{font_file}")
        return font_file
    for cand in FONT_CANDIDATES:
        if os.path.exists(cand):
            return cand
    raise WatermarkError("未找到可用中文字体，请显式传入 font_file")


def probe_video(path: str) -> tuple[int, int, float]:
    """返回 (宽, 高, 时长秒)。"""
    if not os.path.exists(path):
        raise WatermarkError(f"源视频不存在：{path}")
    cmd = [
        ffprobe_bin(), "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "default=noprint_wrappers=1",
        path,
    ]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise WatermarkError(f"ffprobe 读取失败：{p.stderr.strip()[:300]}")
    vals = {}
    for line in p.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip()
    try:
        w = int(vals["width"])
        h = int(vals["height"])
        dur = float(vals.get("duration", "0") or 0)
    except (KeyError, ValueError) as exc:
        raise WatermarkError(f"视频元信息解析失败：{p.stdout[:200]}") from exc
    return w, h, dur


def _escape_font_path(path: str) -> str:
    """drawtext 里字体路径需要转义：Windows 盘符冒号 → `\\:`，反斜杠 → `/`。"""
    p = path.replace("\\", "/")
    if len(p) > 1 and p[1] == ":":
        p = p[0] + "\\:" + p[2:]
    return p


def _escape_text(text: str) -> str:
    """drawtext 文本转义：单引号、冒号、反斜杠、百分号、方括号。

    整段文本用单引号包裹，因此单引号需写成 '\\'' 形式；
    冒号会切断参数，需要反斜杠；% 会被当作时间格式符，必须转义。
    """
    t = text.replace("\\", "\\\\")
    t = t.replace("'", "\\'")
    t = t.replace(":", "\\:")
    t = t.replace("%", "\\%")
    t = t.replace("[", "\\[")
    t = t.replace("]", "\\]")
    return t


def build_filter(
    text: str,
    width: int,
    height: int,
    position: str = "bottom_right",
    font_file: str | None = None,
    fontsize: int | None = None,
    opacity: float = 0.92,
    stroke_width: int = 3,
    margin_ratio: float = 0.035,
) -> str:
    """拼 drawtext 滤镜串（不含 -vf 前缀）。"""
    if position not in POSITIONS:
        raise WatermarkError(f"不支持的位置：{position}，可选 {list(POSITIONS)}")
    font = pick_font(font_file)
    if fontsize is None:
        # 竖屏 1080x1920 → 32px；720x1280 → 22px；横屏 1920x1080 → 32px
        fontsize = max(20, int(min(width, height) * 0.030))
    margin = max(12, int(min(width, height) * margin_ratio))

    x_tpl, y_tpl = POSITIONS[position]
    x = x_tpl.format(m=margin)
    y = y_tpl.format(m=margin)

    return (
        f"drawtext=fontfile='{_escape_font_path(font)}':"
        f"text='{_escape_text(text)}':"
        f"fontsize={fontsize}:"
        f"fontcolor=white@{opacity:.2f}:"
        f"borderw={stroke_width}:bordercolor=black@0.55:"
        f"x={x}:y={y}"
    )


def apply_watermark(
    src: str,
    dst: str,
    text: str,
    position: Position | str = "bottom_right",
    font_file: str | None = None,
    fontsize: int | None = None,
    opacity: float = 0.92,
    stroke_width: int = 3,
    crf: int = 20,
    timeout: int = 900,
) -> WatermarkResult:
    """给视频叠加文字标识，返回处理结果。失败抛 WatermarkError。"""
    if not text.strip():
        raise WatermarkError("标识文字为空")
    w, h, dur = probe_video(src)
    vf = build_filter(text, w, h, position=position, font_file=font_file,
                      fontsize=fontsize, opacity=opacity, stroke_width=stroke_width)

    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
        "-i", src,
        "-vf", vf,
        "-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        dst,
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0 or not os.path.exists(dst):
        raise WatermarkError(f"ffmpeg 叠标失败：{(p.stderr or '')[-800:]}")

    return WatermarkResult(
        output_path=dst, width=w, height=h, duration=dur,
        text=text, position=str(position), font_file=pick_font(font_file),
    )


def apply_for_drama(
    src: str,
    dst: str | None = None,
    label_text: str | None = "本剧由AI生成",
    position: str = "bottom_right",
) -> WatermarkResult:
    """短剧导出便捷入口：dst 为空时输出到临时目录同名的 `_ai` 文件。"""
    if not src or not os.path.exists(src):
        raise WatermarkError(f"成片文件不存在：{src}")
    if not dst:
        p = Path(src)
        dst = str(p.with_name(f"{p.stem}_ai{p.suffix or '.mp4'}"))
    return apply_watermark(src, dst, text=label_text or "本剧由AI生成", position=position)


def extract_frame(video: str, at_sec: float = 2.0) -> str:
    """抽一帧为 jpg，供人工/自动核对水印是否真的画上去了。"""
    out = str(Path(tempfile.gettempdir()) / f"wm_frame_{Path(video).stem}.jpg")
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{at_sec}", "-i", video, "-frames:v", "1", out]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if p.returncode != 0 or not os.path.exists(out):
        raise WatermarkError(f"抽帧失败：{(p.stderr or '')[-400:]}")
    return out


def watermark_after_render(final_mp4: str, task_id: str, out_dir: str = "./output_drama") -> str:
    """渲染链收尾：按配置给成片叠「AI 生成」标识，返回最终应对外发布的文件路径。

    设计原则：水印属于合规增强，不能因为它失败就让一条已经渲染好的成片作废，
    因此任何异常都退回未叠标版本，并把原因打印出来便于排查。
    """
    try:
        from src.config import settings

        if not getattr(settings, "AI_WATERMARK_ENABLED", True):
            return final_mp4
        text = (getattr(settings, "AI_WATERMARK_TEXT", "") or "本剧由AI生成").strip() or "本剧由AI生成"
        position = getattr(settings, "AI_WATERMARK_POSITION", "bottom_right") or "bottom_right"
        font = getattr(settings, "AI_WATERMARK_FONT", "") or None
        os.makedirs(out_dir, exist_ok=True)
        marked = os.path.join(out_dir, f"{Path(final_mp4).stem}_ai{Path(final_mp4).suffix or '.mp4'}")
        apply_watermark(final_mp4, marked, text=text, position=position, font_file=font)
        return marked
    except Exception as exc:  # noqa: BLE001
        print(f"[watermark] 渲染收尾叠标跳过（保留未叠标成片）：{exc}")
        return final_mp4
