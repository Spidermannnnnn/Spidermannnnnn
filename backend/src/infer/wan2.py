"""Wan2.2-5B 本地文生 / 图生视频（子进程链路）。

设计口径与 MuseTalk 链路一致：
- 重依赖（torch / transformers / diffusers）不装进后端主 venv，统一用独立解释器跑
  仓库自带的 ``generate.py``；主进程只做环境自检、组命令、收集产物。
- 权重未下载 / 解释器缺失 / 内存不足 → ``available()`` 明确报不可用，不硬跑、不抛 500。
- 产物落片到调用方指定路径，指纹（sha256/size）由上层任务链路写回，本模块不碰库。

环境变量：
  WAN2_ENABLED       总开关，默认 False
  WAN2_ROOT          仓库根（含 generate.py / wan 包）
  WAN2_CKPT_DIR      权重目录；空则按 WAN2_ROOT/weights 探测
  WAN2_PYTHON        独立 venv 解释器；空则用后端主 venv
  WAN2_TASK          t2v-5B / i2v-5B / ti2v-5B
  WAN2_FRAME_COUNT   帧数（须 4n+1）
  WAN2_MIN_FREE_GB   可用内存门槛，不足即判不可用
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from src.config import settings


class Wan2Error(RuntimeError):
    pass


# 竖屏 / 横屏 / 方屏的内置尺寸（Wan2.2 支持区间内的保守值）
_SIZE_BY_ASPECT = {
    "9:16": "832*1216",
    "16:9": "1216*832",
    "1:1": "1024*1024",
    "4:5": "896*1152",
}


def _root() -> Path:
    root = Path(getattr(settings, "WAN2_ROOT", "") or r"E:\Project\Wan2.2-main")
    if not root.is_dir():
        raise Wan2Error(f"Wan2.2 目录不存在：{root}（请在 .env 配置 WAN2_ROOT）")
    if not (root / "generate.py").exists():
        raise Wan2Error(f"Wan2.2 仓库缺少 generate.py：{root}")
    return root


def _python() -> str:
    py = (getattr(settings, "WAN2_PYTHON", "") or "").strip()
    if py:
        if not os.path.exists(py):
            raise Wan2Error(f"Wan2.2 解释器不存在：{py}（请检查 WAN2_PYTHON）")
        return py
    # 未指定独立解释器时退回后端主 venv
    import sys

    return sys.executable


def _weights_dir() -> Path:
    configured = (getattr(settings, "WAN2_CKPT_DIR", "") or "").strip()
    if configured:
        return Path(configured)
    root = _root()
    for cand in (root / "weights", root):
        if cand.is_dir():
            return cand
    return root / "weights"


def _weights_present(weights_dir: Path) -> bool:
    if not weights_dir.is_dir():
        return False
    for ext in ("*.safetensors", "*.pth", "*.ckpt", "*.pt"):
        if any(weights_dir.rglob(ext)):
            return True
    return False


def _free_ram_gb() -> float | None:
    try:
        import psutil

        return psutil.virtual_memory().available / (1024 ** 3)
    except Exception:  # noqa: BLE001
        return None


def check_env() -> dict:
    """本地 Wan2.2 环境自检：开关、目录、解释器、权重、内存。返回结构化信息供前端/健康探测。"""
    info: dict = {
        "ok": True, "root": None, "python": None, "weights_dir": None,
        "missing_weights": [], "torch": None, "cuda": None, "free_ram_gb": None,
    }
    if not getattr(settings, "WAN2_ENABLED", False):
        info["ok"] = False
        info["error"] = "WAN2_ENABLED=false（本地 Wan2.2 链路未开启）"
        return info

    try:
        info["root"] = str(_root())
        info["python"] = _python()
        info["weights_dir"] = str(_weights_dir())
    except Wan2Error as exc:
        info["ok"] = False
        info["error"] = str(exc)
        return info

    if not _weights_present(Path(info["weights_dir"])):
        info["missing_weights"].append(f"权重目录无权重文件：{info['weights_dir']}")
        info["ok"] = False

    free = _free_ram_gb()
    info["free_ram_gb"] = round(free, 1) if free is not None else None
    need = float(getattr(settings, "WAN2_MIN_FREE_GB", 12.0) or 0)
    if free is not None and free < need:
        info["missing_weights"].append(f"可用内存 {free:.1f}GB < 需要的 {need:.0f}GB")
        info["ok"] = False

    # 解释器内 torch / CUDA 探测（仅在解释器可用时跑，缺权重也能看出环境问题）
    probe = (
        "import json;"
        "d={'torch':False,'cuda':False};"
        "import torch;"
        "d['torch']=torch.__version__;"
        "d['cuda']=torch.cuda.is_available();"
        "print(json.dumps(d))"
    )
    try:
        p = subprocess.run([info["python"], "-c", probe], capture_output=True,
                           text=True, timeout=120)
        if p.returncode == 0:
            import json as _json

            d = _json.loads((p.stdout or "").strip().splitlines()[-1])
            info["torch"] = d.get("torch")
            info["cuda"] = d.get("cuda")
        else:
            info["torch_error"] = (p.stderr or "").strip().splitlines()[-3:]
    except (OSError, subprocess.SubprocessError) as exc:
        info["torch_error"] = str(exc)

    if info["torch"] is None:
        info["ok"] = False
    return info


def wan2_infer(
    *,
    prompt: str,
    out_path: str,
    image: str | None = None,
    aspect: str = "9:16",
    duration: float = 5.0,
    frame_num: int | None = None,
    timeout: int | None = None,
    task: str | None = None,
) -> str:
    """文生 / 图生视频，产物写入 ``out_path``（mp4），返回实际路径。

    prompt : 视频描述提示词
    image  : 参考图（i2v / ti2v 用）；t2v 传 None
    aspect : 9:16 / 16:9 / 1:1 / 4:5
    """
    env_info = check_env()
    if env_info.get("missing_weights"):
        raise Wan2Error("Wan2.2 环境不可用：" + "；".join(env_info["missing_weights"]))
    if not env_info.get("torch"):
        raise Wan2Error("Wan2.2 解释器内缺少 torch，请先安装（如 torch>=2.1 + cu121）")

    root = Path(env_info["root"])
    py = env_info["python"]
    weights_dir = env_info["weights_dir"]

    text = (prompt or "").strip()
    if not text:
        raise Wan2Error("视频提示词为空")

    out_path = Path(out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    task = (task or getattr(settings, "WAN2_TASK", "ti2v-5B") or "ti2v-5B").strip()
    size = _SIZE_BY_ASPECT.get(aspect, "1216*832")
    frame = int(frame_num or getattr(settings, "WAN2_FRAME_COUNT", 81) or 81)
    gpu = int(getattr(settings, "WAN2_GPU_ID", 0) or 0)

    work = Path(tempfile.mkdtemp(prefix="dh_wan2_"))
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(root) + os.pathsep + env.get("PYTHONPATH", "")
    env["CUDA_VISIBLE_DEVICES"] = str(gpu)

    cmd = [
        py, "generate.py",
        "--task", task,
        "--size", size,
        "--frame_num", str(frame),
        "--ckpt_dir", str(weights_dir),
        "--prompt", text,
        "--save_file", str(out_path),
    ]
    # 图生 / 文生图生：带参考图；纯文生不传 --image
    if image and Path(image).is_file():
        cmd += ["--image", str(Path(image).resolve())]

    if timeout is None:
        # 5B 在 4~6G 卡上每帧约 20~40 秒，按帧数给足余量；封顶 1800s
        timeout = min(1800, max(600, frame * 25))

    started = time.time()
    proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True,
                          timeout=timeout, env=env)
    if proc.returncode != 0:
        tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip().splitlines()[-20:]
        raise Wan2Error("Wan2.2 推理失败：\n" + "\n".join(tail))

    if not out_path.exists() or out_path.stat().st_size == 0:
        raise Wan2Error("Wan2.2 推理结束但未产出视频文件")

    print(f"[wan2] {task} {text[:40]} → {out_path}，耗时 {time.time() - started:.1f}s")
    return str(out_path)
