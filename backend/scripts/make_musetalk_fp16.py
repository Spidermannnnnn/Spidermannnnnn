"""把 MuseTalk unet 权重转成 fp16，降低加载峰值内存。

背景：`unet.pth` 是 3.2GB 的 fp32 权重，`UNet.__init__` 里的顺序是
「先按配置建出 3.2GB 结构，再 torch.load 3.2GB 权重」，峰值 ~6.5GB。
15.8GB 笔记本在开着 Docker/浏览器时只剩 4~5GB commit，于是必然
`DefaultCPUAllocator: not enough memory`。fp16 权重 1.6GB，配合
「按 fp16 默认 dtype 建结构」把峰值压到 3GB 以内。

用法（在 MuseTalk 的 venv 里，不要用项目 venv）：
    E:\Project\MuseTalk\.venv\Scripts\python.exe backend\scripts\make_musetalk_fp16.py

逐张量转换而不是 `{k: v.half() for ...}`，是为了让 fp32 张量边转边释放，
峰值只比原文件多一点，不会在 16GB 机器上二次 OOM。
"""
from __future__ import annotations

import gc
import os
import time
from pathlib import Path

import torch

SRC = Path(os.environ.get("MUSETALK_UNET", r"E:\Project\MuseTalk\models\musetalkV15\unet.pth"))


def main() -> int:
    dst = SRC.with_name(SRC.stem + "_fp16.pth")
    if dst.exists():
        print(f"已存在，跳过：{dst}（{dst.stat().st_size / 1024**3:.2f}GB）")
        return 0
    t0 = time.time()
    sd = torch.load(str(SRC), map_location="cpu")
    print(f"loaded {len(sd)} tensors in {time.time() - t0:.1f}s")
    n = 0
    for k in list(sd.keys()):
        v = sd[k]
        if v.is_floating_point():
            sd[k] = v.half()
            del v
            n += 1
    gc.collect()
    torch.save(sd, str(dst))
    print(f"saved {dst} {dst.stat().st_size / 1024 ** 3:.2f}GB, half_tensors={n}, "
          f"{time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
