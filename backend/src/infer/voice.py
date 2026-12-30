"""TTS 选择收口：本地 CosyVoice3 → edge-tts（自动回退）。

上层只调 ``tts_synthesize``，不感知底层是本地模型还是在线语音；
本地未就绪时自动回退 edge-tts，保证流程不中断。

返回：``(音频路径, 实际使用的 provider)``，provider 取值 ``cosyvoice`` / ``edge``。
"""
from __future__ import annotations

import logging
from pathlib import Path

from src.config import settings

logger = logging.getLogger(__name__)


def _cosyvoice_ready() -> tuple[bool, str]:
    try:
        from src.infer import cosyvoice

        info = cosyvoice.check_env()
        reason = "；".join(info.get("missing", [])) or info.get("error") or "ok"
        return bool(info.get("ok")), reason
    except Exception as exc:  # noqa: BLE001
        return False, f"本地 TTS 检查异常: {exc}"


def _edge_synthesize(text: str, voice: str | None, out_path: str) -> str:
    from src.infer import edge_tts

    return edge_tts.tts_generate_sync(text, voice=voice, out_path=out_path)


def tts_synthesize(
    text: str,
    out_path: str,
    voice: str | None = None,
    provider: str | None = None,
) -> tuple[str, str]:
    """合成语音。provider: cosyvoice / edge / auto（缺省取 settings.TTS_PROVIDER）。"""
    text = (text or "").strip()
    if not text:
        raise ValueError("配音文本为空")

    choice = (provider or settings.TTS_PROVIDER or "auto").lower()
    want_local = choice in ("cosyvoice", "auto")

    if want_local:
        ok, why = _cosyvoice_ready()
        if ok:
            try:
                from src.infer import cosyvoice

                path = cosyvoice.tts_infer(text, out_path, voice=voice)
                return path, "cosyvoice"
            except Exception as exc:  # noqa: BLE001
                logger.warning("[tts] 本地 CosyVoice3 合成失败，回退 edge-tts: %s", exc)
        elif choice == "cosyvoice":
            # 显式指定本地但未就绪：抛出明确原因，不静默换引擎
            raise RuntimeError(f"本地 CosyVoice3 未就绪: {why}")
        else:
            logger.info("[tts] 本地 CosyVoice3 未就绪（%s），使用 edge-tts", why)

    return _edge_synthesize(text, voice, out_path), "edge"


def tts_health() -> dict[str, dict]:
    """各 TTS 引擎就绪情况，供健康探测 / 前端展示。"""
    local_ok, local_why = _cosyvoice_ready()
    edge_ok, edge_why = True, "ok"
    try:
        from src.infer import edge_tts

        edge_info = edge_tts.check_env()
        edge_ok = bool(edge_info.get("ok"))
        edge_why = edge_info.get("error") or "ok"
    except Exception as exc:  # noqa: BLE001
        edge_ok, edge_why = False, str(exc)

    return {
        "cosyvoice": {"available": local_ok, "reason": local_why},
        "edge": {"available": edge_ok, "reason": edge_why},
    }
