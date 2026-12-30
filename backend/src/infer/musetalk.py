"""数字人口播（MuseTalk）：图片/视频 + 音频 → 口型同步视频

torch、transformers、gradio 这类依赖很重且与主后端冲突，因此**不装进主 venv**，
统一用 MuseTalk 自己的解释器跑 `scripts/inference.py`，主进程只负责：
1. 前置检查（解释器 / 权重 / ffmpeg）
2. 生成一次性推理配置 yaml
3. 收集产物并落到目标路径

权重与环境的准备见 E:\\Project\\MuseTalk\\download_weights.bat。
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

# 成片「嘴部区域平均亮度」低于这个值就判为 vae 精度问题导致的黑块（正常约 110-130，黑块约 70）
DARK_MOUTH_LUMA = 90.0

# MuseTalk v15 需要的权重（相对 MUSETALK_ROOT）
REQUIRED_WEIGHTS = [
    "models/musetalkV15/unet.pth",
    "models/musetalkV15/musetalk.json",
    "models/sd-vae/config.json",
    "models/sd-vae/diffusion_pytorch_model.bin",
    "models/whisper/config.json",
    "models/whisper/pytorch_model.bin",
    "models/dwpose/dw-ll_ucoco_384.pth",
    "models/face-parse-bisent/79999_iter.pth",
    "models/face-parse-bisent/resnet18-5c106cde.pth",
]

# v1 需要的额外/替代权重
REQUIRED_WEIGHTS_V1 = [
    "models/musetalk/pytorch_model.bin",
    "models/musetalk/musetalk.json",
    "models/musetalk/config.json",
]


class MuseTalkError(RuntimeError):
    pass


def _root() -> Path:
    from src.config import settings

    root = Path(getattr(settings, "MUSETALK_ROOT", "") or r"E:\Project\MuseTalk")
    if not root.is_dir():
        raise MuseTalkError(f"MuseTalk 目录不存在：{root}（请在 .env 配置 MUSETALK_ROOT）")
    return root


def _python() -> str:
    from src.config import settings

    py = getattr(settings, "MUSETALK_PYTHON", "") or str(_root() / ".venv" / "Scripts" / "python.exe")
    if not os.path.exists(py):
        raise MuseTalkError(f"MuseTalk 解释器不存在：{py}（请在 .env 配置 MUSETALK_PYTHON）")
    return py


def check_env() -> dict:
    """数字人环境自检：解释器、torch/CUDA、权重、ffmpeg。逐项返回，便于前端展示。"""
    info: dict = {"ok": True, "root": None, "python": None, "torch": None,
                  "cuda": None, "missing_weights": [], "ffmpeg": None}
    try:
        info["root"] = str(_root())
        info["python"] = _python()
    except MuseTalkError as exc:
        info["ok"] = False
        info["error"] = str(exc)
        return info

    # 解释器内是否有 torch / CUDA
    probe = (
        "import json;"
        "d={'torch':False,'cuda':False,'device':''};"
        "import torch;"
        "d['torch']=torch.__version__;"
        "d['cuda']=torch.cuda.is_available();"
        "d['device']=torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu';"
        "print(json.dumps(d))"
    )
    try:
        p = subprocess.run([info["python"], "-c", probe], capture_output=True, text=True, timeout=120)
        if p.returncode == 0:
            import json as _json

            d = _json.loads((p.stdout or "").strip().splitlines()[-1])
            info["torch"] = d.get("torch")
            info["cuda"] = d.get("cuda")
            info["device"] = d.get("device")
        else:
            info["ok"] = False
            info["torch_error"] = (p.stderr or "").strip().splitlines()[-3:]
    except (OSError, subprocess.SubprocessError) as exc:
        info["ok"] = False
        info["torch_error"] = str(exc)

    from src.config import settings

    version = getattr(settings, "MUSETALK_VERSION", "v15")
    need = list(REQUIRED_WEIGHTS) + (REQUIRED_WEIGHTS_V1 if version == "v1" else [])
    missing = [w for w in need if not (Path(info["root"]) / w).exists()]
    info["missing_weights"] = missing

    try:
        from src.infer.ffmpeg_merge import ffmpeg_bin

        info["ffmpeg"] = ffmpeg_bin()
    except Exception as exc:  # noqa: BLE001
        info["ok"] = False
        info["ffmpeg_error"] = str(exc)

    if missing or info["torch"] is None:
        info["ok"] = False
    return info


def _mouth_luma(video: Path) -> float | None:
    """抽第 2 秒附近一帧，算下半脸区域的平均亮度，用来发现 NaN 造成的黑块。

    返回 None 表示无法判定（视频过短 / ffmpeg 异常），调用方不应据此报错。
    """
    try:
        from src.infer.ffmpeg_merge import ffmpeg_bin
    except Exception:  # noqa: BLE001
        return None
    vf = "crop=iw*0.36:ih*0.20:iw*0.32:ih*0.42,signalstats,metadata=print:file=-"
    try:
        p = subprocess.run(
            [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-ss", "2", "-i", str(video),
             "-vf", vf, "-frames:v", "1", "-f", "null", "-"],
            capture_output=True, text=True, timeout=120,
        )
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"lavfi\.signalstats\.YAVG=([0-9.]+)", (p.stdout or "") + (p.stderr or ""))
    return float(m.group(1)) if m else None


def musetalk_infer(avatar_img_path: str, audio_path: str, out_video_path: str,
                   bbox_shift: int = 0, timeout: int | None = None,
                   extra_args: list[str] | None = None) -> str:
    """图片（或视频）驱动数字人口播。

    avatar_img_path: 人脸图片/视频/图片目录
    audio_path:      TTS 生成的音频（wav/mp3）
    out_video_path:  产物输出路径（mp4）
    """
    for p in (avatar_img_path, audio_path):
        if not os.path.exists(p):
            raise MuseTalkError(f"输入文件不存在：{p}")

    from src.config import settings

    root = _root()
    py = _python()

    env_info = check_env()
    if env_info.get("missing_weights"):
        raise MuseTalkError(
            "MuseTalk 权重缺失，先运行 E:\\Project\\MuseTalk\\download_weights.bat：\n- "
            + "\n- ".join(env_info["missing_weights"])
        )
    if not env_info.get("torch"):
        raise MuseTalkError(
            "MuseTalk 环境里没有 torch，请先安装（如 torch==2.0.1+cu118）"
        )

    version = getattr(settings, "MUSETALK_VERSION", "v15") or "v15"
    batch = int(getattr(settings, "MUSETALK_BATCH_SIZE", 2) or 2)
    use_fp16 = bool(getattr(settings, "MUSETALK_USE_FLOAT16", True))
    gpu = int(getattr(settings, "MUSETALK_GPU_ID", 0) or 0)
    fps = int(getattr(settings, "MUSETALK_FPS", 25) or 25)

    out_path = Path(out_video_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="dh_musetalk_"))
    result_dir = work / "results"
    result_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    # scripts/inference.py 在 scripts/ 下执行，需把仓库根加进 PYTHONPATH 才能 import musetalk 包
    env["PYTHONPATH"] = str(root) + os.pathsep + env.get("PYTHONPATH", "")
    ff = env_info.get("ffmpeg")
    if ff:
        env["PATH"] = f"{os.path.dirname(ff)}{os.pathsep}" + env.get("PATH", "")

    # 推理配置：一个 task，路径写绝对路径避免受 cwd 影响
    cfg_file = work / "task.yaml"
    cfg_file.write_text(
        "task_0:\n"
        f'  video_path: "{(Path(avatar_img_path).resolve()).as_posix()}"\n'
        f'  audio_path: "{(Path(audio_path).resolve()).as_posix()}"\n'
        f"  bbox_shift: {bbox_shift}\n",
        encoding="utf-8",
    )

    out_name = f"{out_path.stem}.mp4"
    # MuseTalk 的 inference.py 默认 unet_config 指向不存在的 ./models/musetalk/config.json，
    # 必须显式指定；v15 用 unet.pth，v1 用 pytorch_model.bin
    if version == "v15":
        unet_model = root / "models" / "musetalkV15" / "unet.pth"
        unet_cfg = root / "models" / "musetalkV15" / "musetalk.json"
    else:
        unet_model = root / "models" / "musetalk" / "pytorch_model.bin"
        unet_cfg = root / "models" / "musetalk" / "musetalk.json"
    cmd = [
        py, "scripts/inference.py",
        "--inference_config", str(cfg_file),
        "--result_dir", str(result_dir),
        "--version", version,
        "--unet_model_path", str(unet_model),
        "--unet_config", str(unet_cfg),
        "--batch_size", str(batch),
        "--gpu_id", str(gpu),
        "--fps", str(fps),
        "--output_vid_name", out_name,
    ]
    ff = env_info.get("ffmpeg")
    if ff:
        cmd += ["--ffmpeg_path", os.path.dirname(ff)]
    if use_fp16:
        cmd.append("--use_float16")
    if extra_args:
        cmd += extra_args

    # 关键点坐标缓存：4GB 卡上 landmark 提取要 5 分钟以上，同一张人像只需算一次
    coord_cache_dir = Path(getattr(settings, "RENDER_TMP_DIR", "") or tempfile.gettempdir()) / "musetalk_coord"
    coord_cache_dir.mkdir(parents=True, exist_ok=True)
    avatar_resolved = Path(avatar_img_path).resolve()
    try:
        st = avatar_resolved.stat()
        sig = f"{avatar_resolved.as_posix()}|{st.st_size}|{int(st.st_mtime)}|{bbox_shift}"
    except OSError:
        sig = avatar_resolved.as_posix()
    coord_cache = coord_cache_dir / f"{avatar_resolved.stem}_{hashlib.md5(sig.encode()).hexdigest()[:10]}.pkl"
    # inference.py 把坐标写到 result_dir/../<图名>.pkl，即 work/<图名>.pkl
    pkl_in_work = work / f"{avatar_resolved.stem}.pkl"
    landmark_script = Path(__file__).resolve().parents[2] / "scripts" / "musetalk_landmark.py"
    if coord_cache.exists():
        shutil.copy2(coord_cache, pkl_in_work)
        print(f"[musetalk] 复用坐标缓存 {coord_cache.name}（跳过 landmark 提取）")
    elif not pkl_in_work.exists():
        if not landmark_script.exists():
            raise MuseTalkError(f"landmark 子进程脚本不存在：{landmark_script}")
        landmark_timeout = 300
        landmark_proc = subprocess.run(
            [py, str(landmark_script), "--image", str(avatar_resolved), "--pkl", str(pkl_in_work)],
            cwd=str(root), capture_output=True, text=True, timeout=landmark_timeout, env=env,
        )
        if landmark_proc.returncode != 0:
            tail = ((landmark_proc.stderr or "") + "\n" + (landmark_proc.stdout or "")).strip().splitlines()[-20:]
            raise MuseTalkError("MuseTalk 关键点提取失败：\n" + "\n".join(tail))
        if not pkl_in_work.exists() or pkl_in_work.stat().st_size == 0:
            raise MuseTalkError("MuseTalk 关键点提取结束，但坐标 pkl 为空")
    cmd.append("--use_saved_coord")

    # 超时按音频时长估算，避免短视频等太久 / 长视频被误杀
    if timeout is None:
        per_min = int(getattr(settings, "RENDER_TIMEOUT_PER_MIN", 120) or 120)
        try:
            from src.infer.ffmpeg_merge import probe

            # 4GB 显卡上 1 秒成片约需 30-60 秒推理，给足余量
            timeout = max(900, int(probe(audio_path)["duration"] / 60 * per_min * 5))
        except Exception:  # noqa: BLE001
            timeout = 1800

    started = time.time()

    def _run(cmd_list: list[str]) -> None:
        try:
            proc = subprocess.run(cmd_list, cwd=str(root), capture_output=True, text=True,
                                  timeout=timeout, env=env)
        except subprocess.TimeoutExpired as exc:
            raise MuseTalkError(f"MuseTalk 推理超时（>{timeout}s）") from exc
        if proc.returncode != 0:
            tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip().splitlines()[-20:]
            raise MuseTalkError("MuseTalk 推理失败：\n" + "\n".join(tail))

    def _latest() -> Path | None:
        files = sorted(result_dir.rglob("*.mp4"), key=lambda f: f.stat().st_mtime, reverse=True)
        return files[0] if files else None

    _run(cmd)
    produced = _latest()
    if produced is None:
        raise MuseTalkError(f"推理结束但没找到产物，检查 {result_dir}")

    # 成片体检：fp16 下偶尔仍会出 NaN 黑块，检到就重跑一次（坐标已缓存，重跑只花 1 分钟左右）
    luma = _mouth_luma(produced)
    if luma is not None and luma < DARK_MOUTH_LUMA:
        print(f"[musetalk] 嘴部区域亮度 {luma:.1f} 偏低（疑似黑块），重跑一次")
        retry = [c for c in cmd if c not in ("--saved_coord", "--use_saved_coord")]
        if pkl_in_work.exists():
            retry.append("--use_saved_coord")
        _run(retry)
        produced = _latest()
        if produced is None:
            raise MuseTalkError(f"重跑后仍没找到产物，检查 {result_dir}")
        luma = _mouth_luma(produced)
        if luma is not None and luma < DARK_MOUTH_LUMA:
            raise MuseTalkError(
                f"数字人成片嘴部区域异常偏暗（YAVG={luma:.1f}），"
                "确认 MuseTalk 的 scripts/inference.py 已打「VAE 保持 fp32」补丁"
                "（E:\\Project\\MuseTalk\\patch_vae_fp32.py）"
            )
    shutil.copy2(produced, out_path)

    # 记住本次算出的坐标，下次换音频可直接复用
    try:
        if not coord_cache.exists() and pkl_in_work.exists() and pkl_in_work.stat().st_size > 0:
            shutil.copy2(pkl_in_work, coord_cache)
    except OSError:
        pass

    if out_path.stat().st_size == 0:
        raise MuseTalkError(f"产物为空：{out_path}")
    print(f"[musetalk] {avatar_img_path} + {audio_path} → {out_path}，耗时 {time.time()-started:.1f}s")
    return str(out_path)
