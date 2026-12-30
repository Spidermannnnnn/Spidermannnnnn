"""多轨时间轴合成：视频轨（转场）+ 字幕轨 + 配乐轨 → 成片。

为什么不用一个巨型 filter_complex：镜头来源是不同 provider（本地数字人 / 云 API /
样片），尺寸、帧率、音轨有无都不一样。先逐条归一化，再做 xfade，失败点可定位，
也不会因为某一条坏片把整条滤镜图炸掉。
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path

from src.config import settings

logger = logging.getLogger(__name__)


def _ffmpeg() -> str:
    return getattr(settings, "FFMPEG_BIN", None) or "ffmpeg"


def _ffprobe() -> str:
    try:
        from src.core.video_watermark import ffprobe_bin

        return ffprobe_bin()
    except Exception:  # noqa: BLE001
        return "ffprobe"


def _run(cmd: list[str], timeout: int = 900) -> None:
    proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "ignore")[-400:]
        raise RuntimeError(f"ffmpeg 失败: {tail}")


def probe(path: str | Path) -> dict:
    out = subprocess.run(
        [_ffprobe(), "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
         "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    try:
        data = json.loads(out.stdout or "{}")
    except json.JSONDecodeError:
        return {"duration": 0.0, "has_audio": False, "width": 0, "height": 0}
    streams = data.get("streams") or []
    return {
        "duration": float((data.get("format") or {}).get("duration") or 0.0),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "width": next((int(s.get("width") or 0) for s in streams if s.get("codec_type") == "video"), 0),
        "height": next((int(s.get("height") or 0) for s in streams if s.get("codec_type") == "video"), 0),
    }


def normalize(src: str | Path, dst: str | Path, size: str = "1080x1920", fps: int = 30) -> dict:
    """统一尺寸/帧率/音轨，保证后续 xfade 不会因参数不一致失败。"""
    w, h = (int(x) for x in size.lower().split("x"))
    info = probe(src)
    cmd = [_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
    has_audio = info["has_audio"]
    if not has_audio:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=44100"]
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps}")
    cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    if has_audio:
        cmd += ["-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest"]
    else:
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-ar", "44100", "-ac", "2",
                "-t", f"{max(info['duration'], 1.0):.3f}"]
    cmd += [str(dst)]
    _run(cmd)
    return probe(dst)


def _srt_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms == 1000:
        s, ms = s + 1, 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(entries: list[tuple[float, float, str]], path: str | Path) -> str:
    """entries = [(start, end, text)]，写成 UTF-8 SRT。"""
    lines = []
    for i, (start, end, text) in enumerate(entries, 1):
        lines += [str(i), f"{_srt_time(start)} --> {_srt_time(end)}", text.strip(), ""]
    Path(path).write_text("\n".join(lines), encoding="utf-8")
    return str(path)


def _subtitle_filter(srt_path: str, sub_cfg: dict) -> str:
    # ffmpeg 在 Windows 上要求把盘符冒号转义；反斜杠统一换成正斜杠
    p = str(srt_path).replace("\\", "/").replace(":", r"\:")
    size = int(sub_cfg.get("font_size") or 26)
    color = sub_cfg.get("color") or "white"
    margin_v = int(sub_cfg.get("margin_v") or 80)
    style = (f"FontName=Microsoft YaHei,FontSize={size},PrimaryColour=&H00FFFFFF"
             if color == "white" else f"FontName=Microsoft YaHei,FontSize={size},PrimaryColour=&H0000FFFF")
    return (f"subtitles='{p}':force_style='{style},OutlineColour=&H80000000,"
            f"BorderStyle=1,Outline=2,Shadow=1,MarginV={margin_v}'")


def compose(
    clips: list[str | Path],
    out_path: str | Path,
    *,
    size: str = "1080x1920",
    fps: int = 30,
    transition: str = "fade",
    transition_dur: float = 0.4,
    srt_path: str | None = None,
    subtitle_cfg: dict | None = None,
    bgm_path: str | None = None,
    bgm_volume: float = 0.3,
    audio_tracks: list[dict] | None = None,
) -> dict:
    """audio_tracks: [{path, type:"bgm"|"sfx", volume, start, end, fade_in, fade_out, loop}]。

    旧调用方只传 bgm_path/bgm_volume 仍兼容；多轨时以 audio_tracks 为准，
    旧单条 bgm 会被并入第一轨兜底。
    """
    work = Path(tempfile.mkdtemp(prefix="timeline_"))
    norm = []
    for i, c in enumerate(clips):
        dst = work / f"n{i}.mp4"
        normalize(c, dst, size, fps)
        norm.append(dst)

    infos = [probe(p) for p in norm]
    durs = [max(1.0, i["duration"]) for i in infos]
    t = max(0.0, min(float(transition_dur), min(durs) / 2 if durs else 0.0))

    # 归并多轨音频：旧单条 bgm 兜底并入，避免老配置丢配乐
    tracks = [dict(x) for x in (audio_tracks or [])]
    if bgm_path and not any(tr.get("type") == "bgm" for tr in tracks):
        tracks.append({"path": str(bgm_path), "type": "bgm",
                       "volume": bgm_volume, "start": 0.0, "end": 0.0,
                       "fade_in": 0.0, "fade_out": 0.0, "loop": True})
    tracks = [tr for tr in tracks if tr.get("path")]

    cmd = [_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error"]
    for p in norm:
        cmd += ["-i", str(p)]

    if len(norm) == 1:
        fc = "[0:v]copy[vout];[0:a]acopy[aout]"
        total = durs[0]
    else:
        parts = []
        offset = 0.0
        cur = "[0:v]"
        for i in range(1, len(norm)):
            offset += durs[i - 1] - t
            outlbl = f"[v{i:02d}]" if i < len(norm) - 1 else "[vout]"
            parts.append(
                f"{cur}[{i}:v]xfade=transition={transition}:duration={t:.3f}:offset={offset:.3f}{outlbl}"
            )
            cur = outlbl
        # 音轨用 acrossfade，时长参数一致，避免 xfade 后音画错位
        acur = "[0:a]"
        for i in range(1, len(norm)):
            albl = f"[a{i:02d}]" if i < len(norm) - 1 else "[aout]"
            parts.append(f"{acur}[{i}:a]acrossfade=d={t:.3f}{albl}")
            acur = albl
        fc = ";".join(parts)
        total = sum(durs) - t * (len(durs) - 1)

    # 有配乐/音效时字幕留到混音那一步再烧（否则字幕会被烧两遍）
    if srt_path and not tracks:
        fc = fc.replace("[vout]", "[vsub]") + ";" + f"[vsub]{_subtitle_filter(srt_path, subtitle_cfg or {})}[vout2]"
        vlabel = "[vout2]"
    else:
        vlabel = "[vout]"

    cmd += ["-filter_complex", fc, "-map", vlabel, "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "44100", "-ac", "2", "-t", f"{total:.3f}"]

    if tracks:
        # 先合成无叠加音轨的中间片，再多轨混音 + 字幕，避免滤镜图里轨间互相干扰
        mixed = work / "mixed.mp4"
        _run(cmd + [str(mixed)])
        _mix_audio(mixed, tracks, out_path, total, srt_path, subtitle_cfg)
        return {"path": str(out_path), "duration": probe(out_path)["duration"],
                "shots": len(norm), "transition": transition, "transition_dur": t}

    cmd += [str(out_path)]
    _run(cmd, timeout=1800)
    return {"path": str(out_path), "duration": probe(out_path)["duration"],
            "shots": len(norm), "transition": transition, "transition_dur": t}


def _clamp_vol(v: float) -> float:
    try:
        return max(0.0, min(float(v), 1.0))
    except (TypeError, ValueError):
        return 0.3


def _mix_audio(video: Path, tracks: list[dict], out: str | Path, total: float,
               srt_path: str | None, subtitle_cfg: dict | None) -> None:
    """人声轨 + 多条 BGM/音效轨混音。

    每轨字段：path, type(bgm/sfx), volume, start, end, fade_in, fade_out, loop。
    start/end 为成片时间轴上的起止秒；end<=0 表示铺满到片尾。
    """
    cmd = [_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(video)]
    chain: list[str] = []
    labels: list[str] = []
    for i, tr in enumerate(tracks, start=1):
        is_loop = bool(tr.get("loop")) or tr.get("type") == "bgm"
        if is_loop:
            cmd += ["-stream_loop", "-1"]
        cmd += ["-i", str(tr["path"])]

        start = max(0.0, float(tr.get("start") or 0.0))
        end = float(tr.get("end") or 0.0)
        end = end if end > 0 else total
        end = max(end, start + 0.1)
        fade_in = min(float(tr.get("fade_in") or 0.0), end - start)
        fade_out = min(float(tr.get("fade_out") or 0.0), end - start)
        vol = _clamp_vol(tr.get("volume"))

        nodes = [f"[{i}:a]volume={vol:.3f}"]
        if start > 0:
            ms = int(round(start * 1000))
            nodes.append(f"adelay={ms}|{ms}")
        if fade_in > 0:
            nodes.append(f"afade=t=in:st={start:.3f}:d={fade_in:.3f}")
        if fade_out > 0:
            nodes.append(f"afade=t=out:st={max(0.0, end - fade_out):.3f}:d={fade_out:.3f}")
        nodes.append("apad")
        lbl = f"[t{i}]"
        nodes.append(lbl)
        chain.append(",".join(nodes))
        labels.append(lbl)

    amix = f"[0:a]{''.join(labels)}amix=inputs={len(tracks) + 1}:duration=first:dropout_transition=2[aout]"
    fc = ";".join(chain + [amix])

    vf = _subtitle_filter(srt_path, subtitle_cfg or {}) if srt_path else None
    cmd += ["-filter_complex", fc, "-map", "0:v:0", "-map", "[aout]"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "44100", "-ac", "2", "-t", f"{total:.3f}", str(out)]
    _run(cmd, timeout=1800)


DEFAULT_CONFIG = {
    "transition": {"type": "fade", "duration": 0.4},
    "subtitle": {"enabled": True, "font_size": 26, "color": "white", "margin_v": 80},
    "bgm": {"url": "", "volume": 0.3},
    # 多轨音频：人声之外的 BGM / 音效轨，[{type,url,volume,start,end,fade_in,fade_out,loop}]
    "audio_tracks": [],
    "size": "1080x1920",
    "fps": 30,
}


def merge_config(raw: dict | None) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    for k, v in (raw or {}).items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg
