"""CosyVoice3 本地 TTS：HTTP 客户端链路（对接 8190 OpenAI 兼容服务）。

部署形态：CosyVoice 以独立 venv 拉起 ``openai_server.py``（OpenAI 兼容 HTTP 服务，
默认 :8190），后端不再走子进程/CLI，而是通过 HTTP 调用：

- 健康探测：``GET  {COSYVOICE_BASE_URL}/v1/models``
- 语音合成：``POST {COSYVOICE_BASE_URL}/v1/audio/speech``
  请求体 ``{input, voice, response_format, speed}``，响应为音频二进制流。

就绪前上层 TTS 选择自动回退 edge-tts，不硬跑、不抛 500。

环境变量 / 配置：
  COSYVOICE_ENABLED    总开关，默认 False
  COSYVOICE_BASE_URL   HTTP 基址，默认 http://127.0.0.1:8190
  COSYVOICE_TIMEOUT    合成超时（秒），CPU 推理慢，默认 180
  COSYVOICE_VOICE      预置音色 / 参考音色名；空则服务端走 zero-shot 默认参考音
"""
from __future__ import annotations

from pathlib import Path

import requests

from src.config import settings


class CosyVoiceError(RuntimeError):
    pass


def _base_url() -> str:
    return (getattr(settings, "COSYVOICE_BASE_URL", "") or "http://127.0.0.1:8190").rstrip("/")


def _default_voice() -> str:
    return (getattr(settings, "COSYVOICE_VOICE", "") or "").strip() or "中文女"


def check_env() -> dict:
    """本地 CosyVoice3 链路自检。未就绪时给出明确原因，供健康探测 / 前端展示。"""
    info: dict = {"ok": True, "base_url": None, "voice": None, "missing": [], "error": None}
    if not getattr(settings, "COSYVOICE_ENABLED", False):
        info["ok"] = False
        info["error"] = "COSYVOICE_ENABLED=false（本地 CosyVoice3 链路未开启）"
        return info

    base = _base_url()
    info["base_url"] = base
    info["voice"] = _default_voice()
    try:
        resp = requests.get(f"{base}/v1/models", timeout=5)
        resp.raise_for_status()
    except requests.exceptions.RequestException as exc:
        info["ok"] = False
        info["error"] = f"CosyVoice3 服务不可达：{base}（{exc}）"
        return info

    return info


def _detect_format(out_path: str) -> str:
    suffix = Path(out_path).suffix.lower()
    return "mp3" if suffix == ".mp3" else "wav"


def tts_infer(text: str, out_path: str, voice: str | None = None) -> str:
    """文本合成语音写入 ``out_path``（wav/mp3），返回实际文件路径。

    就绪前上层不会走到这里；若被直接调用则明确报错，避免静默产出空音频。
    """
    env_info = check_env()
    if not env_info.get("ok"):
        raise CosyVoiceError("本地 CosyVoice3 未就绪：" + (env_info.get("error") or "；".join(env_info.get("missing", []))))

    text = (text or "").strip()
    if not text:
        raise CosyVoiceError("配音文本为空")

    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fmt = _detect_format(str(target))

    payload = {
        "input": text,
        "voice": (voice or "").strip() or _default_voice(),
        "response_format": fmt,
        "speed": 1.0,
    }
    timeout = float(getattr(settings, "COSYVOICE_TIMEOUT", 180.0) or 180.0)

    try:
        resp = requests.post(
            f"{_base_url()}/v1/audio/speech",
            json=payload,
            timeout=timeout,
            stream=True,
        )
        resp.raise_for_status()
        with open(target, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    fh.write(chunk)
    except requests.exceptions.RequestException as exc:
        raise CosyVoiceError(f"CosyVoice3 合成请求失败：{exc}") from exc

    if not target.exists() or target.stat().st_size == 0:
        raise CosyVoiceError(f"CosyVoice3 输出为空：{target}")
    return str(target)
