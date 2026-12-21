"""音视频合成：拼接、音轨替换、BGM 混音（纯 ffmpeg，无第三方 Python 依赖）"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

DEFAULT_W, DEFAULT_H, DEFAULT_FPS = 1080, 1920, 25


class MediaError(RuntimeError):
    pass


def ffmpeg_bin() -> str:
    """ffmpeg 可执行文件：settings.FFMPEG_BIN → PATH → 本机常见路径"""
    from src.config import settings

    candidates = [
        getattr(settings, "FFMPEG_BIN", "") or "",
        shutil.which("ffmpeg") or "",
        r"C:\Users\HP\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe",
        r"D:\Dowload\MSYS\ucrt64\bin\ffmpeg.exe",
        r"C:\ffmpeg\bin\ffmpeg.exe",
        "/usr/bin/ffmpeg",
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise MediaError("找不到 ffmpeg，请在 .env 里配置 FFMPEG_BIN")


def ffprobe_bin() -> str:
    from src.config import settings

    candidates = [
        getattr(settings, "FFPROBE_BIN", "") or "",
        shutil.which("ffprobe") or "",
    ]
    ff = ffmpeg_bin()
    for name in ("ffprobe.exe", "ffprobe"):
        p = os.path.join(os.path.dirname(ff), name)
        if os.path.exists(p):
            candidates.append(p)
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise MediaError("找不到 ffprobe（通常与 ffmpeg 同目录）")


def _run(cmd: list[str], timeout: int = 1800) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        tail = (p.stderr or "").strip().splitlines()[-12:]
        raise MediaError(f"ffmpeg 执行失败（{p.returncode}）：\n" + "\n".join(tail))


def probe(path: str) -> dict:
    """返回 {width,height,duration,fps,has_audio}"""
    p = subprocess.run(
        [ffprobe_bin(), "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, timeout=120,
    )
    if p.returncode != 0:
        raise MediaError(f"无法解析媒体文件：{path}\n{(p.stderr or '')[-300:]}")
    info = json.loads(p.stdout or "{}")
    vs = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    out = {
        "duration": float(info.get("format", {}).get("duration") or 0.0),
        "has_audio": has_audio,
        "width": int(vs.get("width") or 0) if vs else 0,
        "height": int(vs.get("height") or 0) if vs else 0,
        "fps": 0.0,
    }
    if vs and vs.get("avg_frame_rate"):
        num, _, den = vs["avg_frame_rate"].partition("/")
        try:
            out["fps"] = float(num) / float(den) if float(den) else 0.0
        except (ValueError, ZeroDivisionError):
            out["fps"] = 0.0
    return out



# ===== __TTS_PATCH_V1__ 成片音轨: 台词→TTS (ENABLE_TTS_AUDIO=0 默认关, 失败回落静音) =====
import os as _os
import re as _re
import tempfile as _tf
import logging as _lg

TTS_ENABLED = True  # 兼容旧引用；实际闸口见 _tts_enabled()
_TTS_CACHE = {}
_TTS_TEXT = {}          # basename(src) → 台词, 由 routers 注入
_TTS_TEXT_VOICE = {}    # basename(src) → 音色 voice id


def _tts_enabled() -> bool:
    """TTS 总闸：优先 settings（pydantic 已从 .env 解析），回退进程环境变量。"""
    try:
        from src.config import settings
        val = getattr(settings, "ENABLE_TTS_AUDIO", None)
        if val is not None:
            return bool(val)
    except Exception:  # noqa: BLE001
        pass
    return _os.getenv("ENABLE_TTS_AUDIO", "0").strip() in ("1", "true", "True", "yes")


def set_clip_text(src, text):
    """按片段文件名登记台词, 供 _normalize_clip 取用。"""
    if src and text:
        _TTS_TEXT[_os.path.basename(str(src))] = str(text).strip()



def set_clip_text_voice(path, text, voice=None):   # __CLIPTEXT_VOICE_V1__
    """带音色的台词登记; voice为空则退化为纯文本。统一按 basename 键, 与 _tts_for_clip 对齐。"""
    if not path or not text:
        return
    key = _os.path.basename(str(path))
    _TTS_TEXT[key] = str(text).strip()
    if voice:
        _TTS_TEXT_VOICE[key] = voice

def _tts_for_clip(src, dur):
    """有台词→合成mp3返回路径; 无台词/开关关/失败→None(走原有静音分支)。"""
    if not _tts_enabled():
        return None
    _key = _os.path.basename(str(src))
    text = _TTS_TEXT.get(_key, "").strip()
    if not text:
        return None
    voice = _TTS_TEXT_VOICE.get(_key)
    cache_key = "%s|%s|%.2f" % (abs(hash(text)), voice or "", dur)
    if cache_key in _TTS_CACHE:
        return _TTS_CACHE[cache_key]
    try:
        from src.infer.voice import tts_synthesize
        _r = tts_synthesize(text, voice=voice,
                            out_path=_os.path.join(_tf.gettempdir(), "tts_%s.mp3" % abs(hash(cache_key))))
        mp3 = _r[0] if isinstance(_r, (tuple, list)) else _r
        if not mp3 or not isinstance(mp3, str) or not _os.path.exists(mp3) or _os.path.getsize(mp3) < 1000:
            _lg.getLogger(__name__).warning("[tts] 产物无效: %r", _r)
            return None
        _TTS_CACHE[cache_key] = mp3
        _lg.getLogger(__name__).info("[tts] 配音ok %.2fs voice=%s → %s", dur, voice, mp3)
        return mp3
    except ValueError as e:
        _lg.getLogger(__name__).info("[tts] 台词为空,跳过: %s", e)
        return None
    except Exception as e:
        _lg.getLogger(__name__).error("[tts] 合成异常,回落静音: %s: %r", type(e).__name__, e)
        return None
# ===== __TTS_PATCH_V1__ end =====
def _normalize_clip(src: str, dst: str, w: int, h: int, fps: int) -> None:
    """把任意片段统一成 w×h / fps / yuv420p / aac 立体声，便于 concat 直接拼"""
    info = probe(src)
    dur = info["duration"]
    if dur <= 0:
        raise MediaError(f"片段时长为 0，无法拼接：{src}")
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"fps={fps},setsar=1"
    )
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-i", src]
    tts_mp3 = _tts_for_clip(src, dur)                      # __TTS_BRANCH_V1__
    if tts_mp3:
        cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
               "-i", src, "-i", tts_mp3,
               "-filter_complex",
               "[0:v]scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,fps=%d,setsar=1[v]" % (w, h, w, h, fps),
               "-map", "[v]", "-map", "1:a:0",
               "-af", "apad,atrim=duration=%.3f" % dur,
               "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
               "-pix_fmt", "yuv420p", "-r", str(fps),
               "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
               "-t", "%.3f" % dur, dst]
    elif info["has_audio"]:
        # apad 补齐短音轨，再用 -t 卡到视频时长，避免 apad 无限产帧把 ffmpeg 拖死
        cmd += ["-map", "0:v:0", "-map", "0:a:0", "-af", "apad",
                "-c:a", "aac", "-ar", "44100", "-ac", "2", "-t", f"{dur:.3f}"]
    else:
        # 无音轨片段补静音，避免 concat 时音画错位
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-shortest"]
    if not tts_mp3:
        cmd += ["-vf", vf, "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                "-pix_fmt", "yuv420p", "-r", str(fps), dst]
    _run(cmd)


def concat_videos(clip_paths: list[str], out_path: str, width: int = DEFAULT_W,
                  height: int = DEFAULT_H, fps: int = DEFAULT_FPS) -> str:
    """顺序拼接多个片段；自动统一尺寸/帧率/采样率，缺音轨补静音。"""
    if not clip_paths:
        raise MediaError("流程已完成但没有产出任何视频片段。常见原因：①数字人节点未连接 TTS 上游（无配音无法驱动口型）；②人像素材未配置；③数字人推理失败。请查看节点日志")
    missing = [p for p in clip_paths if not os.path.exists(p)]
    if missing:
        raise MediaError(f"片段不存在：{missing}")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dh_concat_") as tmp:
        norm_list = []
        for i, src in enumerate(clip_paths):
            d = os.path.join(tmp, f"norm_{i:03d}.mp4")
            _normalize_clip(src, d, width, height, fps)
            norm_list.append(d)

        list_file = os.path.join(tmp, "concat.txt")
        with open(list_file, "w", encoding="utf-8") as f:
            for p in norm_list:
                f.write(f"file '{Path(p).as_posix()}'\n")
        _run([ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
              "-f", "concat", "-safe", "0", "-i", list_file,
              "-c", "copy", "-movflags", "+faststart", out_path])

    if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
        raise MediaError(f"拼接产物为空：{out_path}")
    return out_path


def merge_video_audio(video_path: str, audio_path: str, out_path: str,
                      shortest: bool = True) -> str:
    """把音频换成/合并到视频（视频流直接拷贝，不重新编码）"""
    for p in (video_path, audio_path):
        if not os.path.exists(p):
            raise MediaError(f"文件不存在：{p}")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
           "-i", video_path, "-i", audio_path,
           "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
           "-c:a", "aac", "-ar", "44100", "-ac", "2"]
    if shortest:
        cmd.append("-shortest")
    cmd += ["-movflags", "+faststart", out_path]
    _run(cmd)
    return out_path


def mix_bgm(video_path: str, bgm_path: str, out_path: str, volume: float = 0.25) -> str:
    """给视频混入背景音乐（原声保留，BGM 音量可调）"""
    for p in (video_path, bgm_path):
        if not os.path.exists(p):
            raise MediaError(f"文件不存在：{p}")
    if not 0 < volume <= 1:
        raise MediaError("volume 取值 (0, 1]")
    info = probe(video_path)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
           "-i", video_path, "-stream_loop", "-1", "-i", bgm_path]
    if info["has_audio"]:
        fc = (f"[1:a]volume={volume},atrim=0:{info['duration']:.3f}[bg];"
              f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=0[aout]")
        cmd += ["-filter_complex", fc, "-map", "0:v:0", "-map", "[aout]"]
    else:
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-af", f"volume={volume}"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2",
            "-t", f"{info['duration']:.3f}", "-movflags", "+faststart", out_path]
    _run(cmd)
    return out_path
