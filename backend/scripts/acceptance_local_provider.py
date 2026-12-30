"""镜头级本地 Provider（MuseTalk）真实出片验收。

用法（CWD=backend）：
  ..\\.venv\\Scripts\\python.exe scripts\\acceptance_local_provider.py

默认使用资产库参考图 `backend/uploads/avatars/linwan.png` 与一句短台词；
脚本会通过 `resolve_provider("local")` 走正式 Provider 抽象，而不是直接调用
`musetalk_infer`，用于验收镜头级 Provider 接入是否可用。
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys_path_inserted = False
if str(ROOT) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(ROOT))


def _free_ram_gb() -> float | None:
    try:
        import psutil

        return round(psutil.virtual_memory().available / 1024**3, 2)
    except Exception:  # noqa: BLE001
        return None


def _ffprobe(path: Path) -> dict:
    from src.infer.ffmpeg_merge import ffprobe_bin

    cmd = [
        ffprobe_bin(), "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=index,codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json", str(path),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"ffprobe 失败: {p.stderr[:300]}")
    return json.loads(p.stdout or "{}")


def _extract_frames(video: Path, out_dir: Path) -> list[dict]:
    from src.infer.ffmpeg_merge import ffmpeg_bin

    out_dir.mkdir(parents=True, exist_ok=True)
    meta = _ffprobe(video)
    fmt = meta.get("format", {})
    duration = float(fmt.get("duration") or 0)
    points = [0.5, max(0.5, duration / 2), max(0.5, duration - 0.5)]
    frames: list[dict] = []
    for idx, sec in enumerate(points, start=1):
        if duration > 0 and sec > duration:
            sec = max(0.1, duration - 0.1)
        frame = out_dir / f"frame_{idx}.jpg"
        cmd = [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{sec:.2f}", "-i", str(video), "-frames:v", "1", str(frame),
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        frames.append({
            "second": round(sec, 2),
            "path": str(frame),
            "exists": frame.exists(),
            "size": frame.stat().st_size if frame.exists() else 0,
            "ffmpeg_ok": p.returncode == 0,
        })
    return frames


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default=str(ROOT / "uploads" / "avatars" / "linwan.png"))
    ap.add_argument("--text", default="你好，我是林晚，今天第一次出镜，很高兴见到大家。")
    ap.add_argument("--voice", default="zh-CN-XiaoxiaoNeural")
    ap.add_argument("--duration", type=float, default=5.0)
    ap.add_argument("--aspect", default="9:16")
    ap.add_argument("--quality", default="draft")
    ap.add_argument("--provider", default="local")
    ap.add_argument("--out-dir", default=str(ROOT.parent / "logs" / "musetalk_acceptance"))
    args = ap.parse_args()

    image = Path(args.image)
    if not image.exists():
        raise SystemExit(f"参考图不存在: {image}")

    out_dir = Path(args.out_dir)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    case_dir = out_dir / stamp
    case_dir.mkdir(parents=True, exist_ok=True)

    evidence: dict[str, object] = {
        "started_at": datetime.utcnow().isoformat() + "Z",
        "args": vars(args),
        "image": str(image),
        "image_size": image.stat().st_size,
        "free_ram_before_gb": _free_ram_gb(),
        "provider": {},
    }

    from src.core.video_provider import resolve_provider

    provider = resolve_provider(args.provider)
    ok, reason = provider.available()
    evidence["provider"] = {"name": provider.name, "available": ok, "reason": reason}
    if not ok:
        evidence["finished_at"] = datetime.utcnow().isoformat() + "Z"
        (case_dir / "evidence.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        raise SystemExit(f"本地 Provider 不可用: {reason}")

    t0 = time.time()
    try:
        result = provider.generate(
            prompt="镜头验收：单人正面口播，自然表情，9:16 竖屏。",
            duration=args.duration,
            aspect=args.aspect,
            quality=args.quality,
            refs=[str(image)],
            shot_id=None,
            dialogue=args.text,
            voice_id=args.voice,
        )
        elapsed = round(time.time() - t0, 2)
        source = Path(result.path)
        if not source.exists() or source.stat().st_size == 0:
            raise RuntimeError("Provider 未产出非空视频文件")

        video = case_dir / "local_provider_shot.mp4"
        shutil.copy2(source, video)
        probe = _ffprobe(video)
        frames = _extract_frames(video, case_dir / "frames")

        streams = probe.get("streams", [])
        has_video = any(s.get("codec_type") == "video" for s in streams)
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
        duration = float(probe.get("format", {}).get("duration") or 0)

        evidence.update({
            "elapsed_sec": elapsed,
            "result_provider": result.provider,
            "result_meta": result.meta,
            "video": str(video),
            "video_size": video.stat().st_size,
            "probe": probe,
            "frames": frames,
            "checks": {
                "video_file_exists": video.exists(),
                "video_non_empty": video.stat().st_size > 0,
                "has_video_stream": has_video,
                "has_audio_stream": has_audio,
                "duration_gt_0": duration > 0,
                "frames_extracted": all(f["exists"] and f["ffmpeg_ok"] for f in frames),
            },
            "free_ram_after_gb": _free_ram_gb(),
            "status": "success",
        })
    except Exception as exc:  # noqa: BLE001
        evidence.update({
            "elapsed_sec": round(time.time() - t0, 2),
            "free_ram_after_gb": _free_ram_gb(),
            "status": "failed",
            "error": str(exc)[:1000],
        })
        (case_dir / "evidence.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        raise

    evidence["finished_at"] = datetime.utcnow().isoformat() + "Z"
    (case_dir / "evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(evidence, ensure_ascii=False, indent=2))

    checks = evidence["checks"]
    if not all(checks.values()):
        raise SystemExit(f"验收检查未通过: {checks}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
