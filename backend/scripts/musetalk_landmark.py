"""MuseTalk 关键点/bbox 提取子进程。

单独成进程是为了在主推理进程启动 UNet/VAE 前释放 dwpose、FaceAlignment 等
预处理模型占用的显存；4GB 显存机器上同进程常驻这些模型会挤压 UNet 推理。

由 `src.infer.musetalk` 调用，不建议手工长期使用。
"""
from __future__ import annotations

import argparse
import os
import pickle
import sys
from pathlib import Path

ROOT = Path(r"E:\Project\MuseTalk")
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--pkl", required=True)
    args = ap.parse_args()

    from musetalk.utils.preprocessing import get_landmark_and_bbox

    coord_list, _ = get_landmark_and_bbox([args.image], 0)
    out = Path(args.pkl)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        pickle.dump(coord_list, fh)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
