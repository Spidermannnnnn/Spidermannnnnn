"""分步诊断 MuseTalk 人脸关键点/bbox 提取。

用法（MuseTalk 独立虚拟环境）：
  E:\\Project\\MuseTalk\\.venv\\Scripts\\python.exe scripts\\diag_musetalk_stage.py --image <png> --pkl <out.pkl>
"""
from __future__ import annotations

import argparse
import os
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(r"E:\Project\MuseTalk")
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--pkl", required=True)
    args = ap.parse_args()

    import torch
    log(f"torch={torch.__version__} cuda={torch.cuda.is_available()} device={torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu'}")

    t = time.time()
    log("import preprocessing（会初始化 mmdet/face alignment）")
    from musetalk.utils.preprocessing import get_landmark_and_bbox, read_imgs
    log(f"preprocessing import 完成 {time.time()-t:.1f}s")

    t = time.time()
    log(f"read image: {args.image}")
    frames = read_imgs([args.image])
    log(f"read_imgs 完成 {time.time()-t:.1f}s shape={frames[0].shape}")

    t = time.time()
    log("landmark/bbox 提取开始")
    coord_list, frame_list = get_landmark_and_bbox([args.image], 0)
    log(f"landmark/bbox 完成 {time.time()-t:.1f}s bbox={coord_list[0]} frame={frame_list[0].shape}")

    out = Path(args.pkl)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        pickle.dump(coord_list, fh)
    log(f"pkl 已保存: {out} size={out.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
