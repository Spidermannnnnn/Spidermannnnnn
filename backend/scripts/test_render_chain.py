"""渲染链端到端自检与试跑

用法（CWD=backend）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_render_chain.py --check
  ..\\.venv\\Scripts\\python.exe scripts\\test_render_chain.py --run   # 无 MuseTalk 时自动跳过数字人
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OUT = Path(tempfile.gettempdir()) / "dh_render_test"


def check() -> dict:
    from src.infer import edge_tts, ffmpeg_merge, musetalk

    print("=" * 70)
    print("1) ffmpeg / ffprobe")
    r = {}
    try:
        r["ffmpeg"] = ffmpeg_merge.ffmpeg_bin()
        r["ffprobe"] = ffmpeg_merge.ffprobe_bin()
        print(f"   ffmpeg : {r['ffmpeg']}")
        print(f"   ffprobe: {r['ffprobe']}")
    except Exception as exc:  # noqa: BLE001
        print(f"   ❌ {exc}")
        r["ffmpeg_error"] = str(exc)

    print("2) edge-tts")
    info = edge_tts.check_env()
    print(f"   src={info.get('src')} version={info.get('version')} 音色={info.get('default_voice')}")
    if not info["ok"]:
        print(f"   ❌ {info.get('error')}")
    r["tts"] = info

    print("3) MuseTalk 数字人环境")
    m = musetalk.check_env()
    print(f"   root={m.get('root')}")
    print(f"   python={m.get('python')}")
    print(f"   torch={m.get('torch')} cuda={m.get('cuda')} device={m.get('device')}")
    if m.get("missing_weights"):
        print(f"   ⚠️  缺失权重 {len(m['missing_weights'])} 项：")
        for w in m["missing_weights"]:
            print(f"      - {w}")
    if m.get("torch_error"):
        print(f"   ❌ torch: {m['torch_error']}")
    print(f"   结论: {'可用' if m['ok'] else '不可用'}")
    r["musetalk"] = m
    print("=" * 70)
    return r


def run_demo(with_digital_human: bool = False) -> bool:
    """TTS → (可选数字人) → 拼片 → 混 BGM → 叠 AI 标识"""
    from src.config import settings
    from src.core.video_watermark import apply_watermark
    from src.infer import edge_tts, ffmpeg_merge, musetalk

    OUT.mkdir(parents=True, exist_ok=True)
    print("① TTS 合成配音")
    import asyncio

    l1 = asyncio.run(edge_tts.tts_generate("我是这座城里最不起眼的赘婿，但今天，我要让所有人重新认识我。",
                                          out_path=str(OUT / "line1.mp3")))
    l2 = asyncio.run(edge_tts.tts_generate("三年了，我等的不只是这一天，还有一个说法。",
                                          out_path=str(OUT / "line2.mp3")))
    print(f"   {l1}  {Path(l1).stat().st_size} B")
    print(f"   {l2}  {Path(l2).stat().st_size} B")

    clips = []
    if with_digital_human:
        env = musetalk.check_env()
        if not env["ok"]:
            print("   数字人环境不可用，跳过该步骤（见 --check 报告）")
        else:
            print("② MuseTalk 数字人（用一张测试人像）")
            face = OUT / "face.jpg"
            if not face.exists():
                subprocess.run([ffmpeg_merge.ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
                                "-f", "lavfi", "-i", "color=c=0x1f2937:s=720x1280:d=1",
                                "-frames:v", "1", str(face)], check=False)
            v1 = musetalk.musetalk_infer(str(face), l1, str(OUT / "dh1.mp4"))
            v2 = musetalk.musetalk_infer(str(face), l2, str(OUT / "dh2.mp4"))
            clips = [v1, v2]

    if not clips:
        print("② 用 ffmpeg 生成占位口播片段（验证拼接/混音链路）")
        for i, (audio, color) in enumerate([(l1, "0x2b3a4a"), (l2, "0x3a2b4a")], start=1):
            dur = ffmpeg_merge.probe(audio)["duration"]
            silent = OUT / f"card{i}.mp4"
            subprocess.run([ffmpeg_merge.ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
                            "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920:d={dur:.2f}",
                            "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "25",
                            str(silent)], check=True)
            clips.append(ffmpeg_merge.merge_video_audio(str(silent), audio, str(OUT / f"clip{i}.mp4")))
            print(f"   clip{i}.mp4 时长 {dur:.2f}s")

    print("③ 拼接成片")
    merged = ffmpeg_merge.concat_videos(clips, str(OUT / "merged.mp4"))
    print(f"   {merged} → {ffmpeg_merge.probe(merged)['duration']:.2f}s")

    print("④ 混入 BGM")
    bgm = OUT / "bgm.mp3"
    if not bgm.exists():
        subprocess.run([ffmpeg_merge.ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=8",
                        "-c:a", "libmp3lame", str(bgm)], check=False)
    mixed = ffmpeg_merge.mix_bgm(merged, str(bgm), str(OUT / "mixed.mp4"), volume=0.2)
    print(f"   {mixed}")

    print("⑤ 叠 AI 生成标识")
    final = OUT / "final_ai.mp4"
    apply_watermark(mixed, str(final), text="本剧由AI生成", position="bottom_right")
    print(f"   {final}  {final.stat().st_size} B")

    print("⑥ 抽帧核对")
    from src.core.video_watermark import extract_frame

    print(f"   {extract_frame(str(final), 1.0)}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--with-digital-human", action="store_true")
    args = ap.parse_args()
    if not (args.check or args.run):
        ap.print_help()
        return 2
    if args.check:
        check()
    if args.run:
        print()
        return 0 if run_demo(args.with_digital_human) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
