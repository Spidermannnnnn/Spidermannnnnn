"""人脸 / 特征向量提取（P4-1 真实模型接入）。

双通道、可插拔、失败回退启发式：

  - ``insightface`` 本地：lazy 加载 ``FaceAnalysis``，模型权重放置到
    ``~/.insightface/models``（buffalo_s / buffalo_l）；模型缺失或依赖不可用
    时优雅失败，不阻断主流程。
  - ``remote`` 远端 HTTP 服务：POST 图片 URL 到 ``FACE_EMBED_REMOTE_URL``，
    响应里取 ``embedding`` / ``vector`` / ``data.embedding`` 向量。

``FACE_EMBED_PROVIDER``：
  - ``auto``：先本地 insightface，取不到再走远端 HTTP；
  - ``insightface``：强制本地；
  - ``remote``：强制远端 HTTP；
  - ``none``：关闭向量精排。

任一通道不可用 / 提取不到人脸时返回 ``None``，一致性比对自动回退启发式指纹。
"""
from __future__ import annotations

import os
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, List

from src.config import settings
from src.core import storage

# 允许的最小向量维度；任意维度都参与余弦比较，这里仅做兜底校验。
_MIN_DIM = 8

# insightface FaceAnalysis 单例；加载失败后标记 _app_failed 避免每张图重复重试。
_app: Any = None
_app_failed: bool = False


def _normalize(vec: List[float] | None) -> List[float] | None:
    if not vec or len(vec) < _MIN_DIM:
        return None
    try:
        return [float(x) for x in vec]
    except (TypeError, ValueError):
        return None


def _read_image_bytes(url: str) -> bytes | None:
    """读取参考图字节：本地存储映射 -> http 直链 -> MinIO 兜底。"""
    if not url:
        return None

    local = storage.local_path_for_url(url)
    if local and local.is_file():
        try:
            return local.read_bytes()
        except OSError:
            pass

    if url.startswith("http://") or url.startswith("https://"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "face-embed"})
            with urllib.request.urlopen(req, timeout=settings.FACE_EMBED_TIMEOUT) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            return None

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
    tmp.close()
    try:
        if storage.fetch_object_to(url, tmp.name):
            with open(tmp.name, "rb") as f:
                return f.read()
        return None
    except Exception:  # noqa: BLE001
        return None
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def _project_root() -> Path:
    """后端工程根：backend/src/core/face_embed.py 向上三级。"""
    return Path(__file__).resolve().parent.parent.parent.parent


def _model_dir() -> Path | None:
    """解析本地 insightface 模型目录（含 *.onnx）。

    优先 ``FACE_EMBED_MODEL_ROOT``，否则用工程内 ``models/insightface/<model>``；
    兼容标准布局 ``<root>/models/<model>``。目录缺失返回 None，**不触发在线下载**
    （服务以 LocalSystem 运行时读不到用户家目录模型，在线下载会卡死事件循环）。
    """
    root = settings.FACE_EMBED_MODEL_ROOT.strip()
    base = Path(root).expanduser() if root else (_project_root() / "models" / "insightface")
    for cand in (base / settings.FACE_EMBED_MODEL, base / "models" / settings.FACE_EMBED_MODEL):
        if cand.is_dir() and list(cand.glob("*.onnx")):
            return cand
    return None


def _get_insightface_app() -> Any:
    """懒加载并缓存 FaceAnalysis 实例；失败/无本地模型返回 None。"""
    global _app, _app_failed
    if _app is not None:
        return _app
    if _app_failed:
        return None
    try:
        from insightface.app import FaceAnalysis  # type: ignore

        providers = (
            ["CUDAExecutionProvider"]
            if settings.FACE_EMBED_DEVICE.upper() == "CUDA"
            else ["CPUExecutionProvider"]
        )
        mdir = _model_dir()
        if mdir is None:
            # 工程内无本地模型：不在线下载，标记失败回退启发式指纹。
            _app_failed = True
            return None
        # 直传模型目录绝对路径，绕过 ~/.insightface 家目录解析与在线下载。
        app = FaceAnalysis(name=str(mdir), providers=providers)
        app.prepare(ctx_id=0, det_size=(640, 640))
        _app = app
        return _app
    except Exception:  # noqa: BLE001
        _app_failed = True
        return None


def _embed_local(url: str) -> List[float] | None:
    """本地 insightface 提取首个检测到人脸的特征向量。"""
    app = _get_insightface_app()
    if app is None:
        return None
    data = _read_image_bytes(url)
    if not data:
        return None
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return None
        faces = app.get(img)
        if not faces:
            return None
        return _normalize(faces[0].normed_embedding.tolist())
    except Exception:  # noqa: BLE001
        return None


def _embed_remote(url: str) -> List[float] | None:
    """远端 HTTP 服务提取向量；兼容多种响应结构。"""
    if not settings.FACE_EMBED_REMOTE_URL:
        return None
    try:
        import requests

        headers = {"Content-Type": "application/json"}
        if settings.FACE_EMBED_REMOTE_TOKEN:
            headers["Authorization"] = f"Bearer {settings.FACE_EMBED_REMOTE_TOKEN}"
        resp = requests.post(
            settings.FACE_EMBED_REMOTE_URL,
            json={"image_url": url, "url": url},
            headers=headers,
            timeout=settings.FACE_EMBED_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
        vec = payload.get("embedding") or payload.get("vector")
        if vec is None and isinstance(payload.get("data"), dict):
            vec = payload["data"].get("embedding") or payload["data"].get("vector")
        return _normalize(vec)
    except Exception:  # noqa: BLE001
        return None


def extract_embedding_from_url(url: str) -> List[float] | None:
    """从单张参考图 URL 提取特征向量；不可用返回 None（回退启发式）。"""
    if not url:
        return None
    provider = settings.FACE_EMBED_PROVIDER.strip().lower()
    if provider == "none":
        return None
    if provider == "insightface":
        return _embed_local(url)
    if provider == "remote":
        return _embed_remote(url)
    # auto：本地优先，取不到再走远端
    vec = _embed_local(url)
    return vec if vec is not None else _embed_remote(url)


def extract_embedding_from_images(urls: list[str]) -> List[float] | None:
    """从多张参考图中取首个可提取的特征向量。"""
    for u in urls or []:
        vec = extract_embedding_from_url(u)
        if vec is not None:
            return _normalize(vec)
    return None


def store_embedding(asset: Any, vec: List[float]) -> None:
    """把向量写入资产 consistency.embedding（不覆盖既有指纹/版本）。"""
    if vec is None:
        return
    cons = dict(getattr(asset, "consistency", None) or {})
    cons["embedding"] = _normalize(vec)
    asset.consistency = cons
