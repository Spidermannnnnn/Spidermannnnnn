"""离线批量叠「AI 生成」标识（CLI）

用法（工作目录任意）：
  # 单文件，输出到同目录 *_ai.mp4
  ..\\.venv\\Scripts\\python.exe scripts\\watermark_video.py --src D:\\out\\ep01.mp4

  # 指定输出、位置、文案
  ..\\.venv\\Scripts\\python.exe scripts\\watermark_video.py ^
      --src D:\\out\\ep01.mp4 --dst D:\\out\\ep01_ai.mp4 ^
      --text "本剧由AI生成" --position bottom_right

  # 整目录批量（只处理 mp4/mov，已存在的 *_ai 文件跳过）
  ..\\.venv\\Scripts\\python.exe scripts\\watermark_video.py --dir D:\\out --apply-suffix

  # 只自检环境，不处理
  ..\\.venv\\Scripts\\python.exe scripts\\watermark_video.py --check
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.video_watermark import (  # noqa: E402
    POSITIONS,
    WatermarkError,
    apply_watermark,
    extract_frame,
    ffmpeg_bin,
    pick_font,
    probe_video,
)

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".flv", ".m4v"}


def check() -> int:
    print("ffmpeg:", end=" ")
    try:
        print(ffmpeg_bin())
    except WatermarkError as exc:
        print(f"❌ {exc}")
        return 1
    print("中文字体:", end=" ")
    try:
        print(pick_font())
    except WatermarkError as exc:
        print(f"❌ {exc}")
        return 1
    for pos in POSITIONS:
        print(f"  位置预设: {pos}")
    print("环境自检通过")
    return 0


def process(src: Path, dst: Path, text: str, position: str, fontsize: int | None, frame: bool) -> bool:
    try:
        w, h, dur = probe_video(str(src))
        res = apply_watermark(str(src), str(dst), text=text, position=position, fontsize=fontsize)
        print(f"✅ {src.name} → {dst.name}  {w}x{h} {dur:.1f}s  文案=「{res.text}」 位置={res.position}")
        if frame:
            print(f"   抽帧核对: {extract_frame(str(dst), min(2.0, max(dur / 2, 0.5)))}")
        return True
    except WatermarkError as exc:
        print(f"❌ {src.name} 失败：{exc}")
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description="给视频叠 AI 生成标识")
    ap.add_argument("--src", help="单个源视频路径")
    ap.add_argument("--dst", help="输出路径，缺省为源文件名加 _ai")
    ap.add_argument("--dir", help="目录：批量处理目录下的视频文件")
    ap.add_argument("--text", default="本剧由AI生成", help="标识文案")
    ap.add_argument("--position", default="bottom_right", choices=list(POSITIONS))
    ap.add_argument("--fontsize", type=int, default=None, help="不填按视频短边 3% 自适应")
    ap.add_argument("--frame", action="store_true", help="处理完抽一帧核对")
    ap.add_argument("--check", action="store_true", help="只做环境自检")
    args = ap.parse_args()

    if args.check:
        return check()
    if not args.src and not args.dir:
        ap.print_help()
        return 2

    if args.src:
        src = Path(args.src)
        if not src.exists():
            print(f"源文件不存在：{src}")
            return 1
        dst = Path(args.dst) if args.dst else src.with_name(f"{src.stem}_ai{src.suffix or '.mp4'}")
        return 0 if process(src, dst, args.text, args.position, args.fontsize, args.frame) else 1

    root = Path(args.dir)
    if not root.is_dir():
        print(f"目录不存在：{root}")
        return 1
    files = [p for p in sorted(root.iterdir()) if p.suffix.lower() in VIDEO_EXT and "_ai" not in p.stem]
    if not files:
        print(f"{root} 下没有可处理的视频文件")
        return 0
    ok = sum(process(p, p.with_name(f"{p.stem}_ai{p.suffix}"), args.text, args.position, args.fontsize, args.frame)
             for p in files)
    print(f"\n完成：{ok}/{len(files)}")
    return 0 if ok == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main())
