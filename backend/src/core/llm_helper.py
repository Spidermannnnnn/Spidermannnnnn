# -*- coding: utf-8 -*-
"""LLM 剧本生成适配器（OpenAI 兼容：DeepSeek / Qwen / 方舟等）。

口径与现役 video_provider / volc_moderation 对齐：
- 缺 Key 或未配置端点 → 不抛 500，返回本地占位模板（标注「本地兜底模板｜非 AI 生成」）；
- 上游调用异常 → 降级占位 + 日志，绝不把异常抛成 500；
- 现役剧本主链路在 routers/script_gen.py（本地模板兜底），本 helper 为兼容残留收口，
  现役无同步调用方，重新启用前先对齐模型与参数。

配置优先：DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL，其次 LLM_API_KEY / LLM_API_URL。
"""
from __future__ import annotations

import logging

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

_FALLBACK_BANNER = "【本地兜底模板｜非 AI 生成】"


def _endpoint() -> tuple[str, str, str]:
    """返回 (base_url, api_key, model)；任一关键项缺失即判为不可用。"""
    key = (settings.DEEPSEEK_API_KEY or settings.LLM_API_KEY or "").strip()
    base = (settings.DEEPSEEK_BASE_URL or settings.LLM_BASE_URL or settings.LLM_API_URL or "").strip()
    model = (settings.DEEPSEEK_MODEL or settings.LLM_MODEL or "deepseek-chat").strip()
    return base, key, model


def available() -> tuple[bool, str]:
    base, key, model = _endpoint()
    if not key:
        return False, "未配置 LLM_API_KEY / DEEPSEEK_API_KEY"
    if not base:
        return False, "未配置 LLM_API_URL / DEEPSEEK_BASE_URL"
    if not model:
        return False, "未配置模型 ID"
    return True, "ok"


def _fallback_script(prompt: str) -> str:
    topic = (prompt or "短剧主题").strip()[:60]
    return "\n".join([
        _FALLBACK_BANNER,
        "说明：当前未配置 LLM Key，以下为系统内置占位模板，仅用于跑通流程，不是模型输出。",
        "",
        f"【剧名】{topic}（模板示例）",
        "【人物小传】主角：被低估的普通人，开局受挫后逐步反转；对手：掌握资源的上位者；助攻：主角唯一信任的人。",
        "",
        "第1集",
        "场景：夜间 · 城市街角 / 室内（模板占位）",
        "台词：主角——「这件事，今天必须有个结果。」",
        "钩子：结尾留下悬念，引导观众继续看下一集。",
        "",
        "【END 本地兜底模板】配置 LLM_API_KEY 后重新生成即可得到真实模型剧本。",
    ])


async def llm_generate_script(prompt: str, model: str = "") -> str:
    """生成剧本；缺 Key / 上游异常时降级本地占位模板，不抛 500。"""
    base, key, configured_model = _endpoint()
    use_model = (model or configured_model).strip()
    ok, why = available()
    if not ok:
        logger.info("[llm] 未启用：%s", why)
        return _fallback_script(prompt)

    payload = {
        "model": use_model,
        "messages": [
            {"role": "system", "content": "你是专业短剧编剧，输出适合数字人直播的短剧剧本，分台词、场景描述，简洁，适合直接 TTS 配音。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
    }
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                base.rstrip("/") + "/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {key}"},
            )
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001
        logger.warning("[llm] 上游调用失败，降级占位模板: %s", exc)
        return _fallback_script(prompt)
