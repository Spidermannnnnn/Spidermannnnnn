"""TTS 配音：走本机 edge-tts 仓库（微软在线语音，免费、无需密钥）

优先级：
1. settings.EDGE_TTS_SRC 指向的本地仓库（可离线锁定版本）
2. 已安装的 edge_tts 包
产物统一转成 mp3，采样率 44.1k，方便后续和数字人视频合成。
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"

# 内置中文音色字典：完整 edge 音色名 → 性别
VOICE_DIRECTORY = {
    "zh-CN-XiaoxiaoNeural": "female",
    "zh-CN-XiaoyiNeural": "female",
    "zh-CN-XiaomoNeural": "female",
    "zh-CN-XiaoshuangNeural": "female",
    "zh-CN-YunjianNeural": "male",
    "zh-CN-YunxiNeural": "male",
    "zh-CN-YunyangNeural": "male",
    "zh-CN-YunfengNeural": "male",
}

# 音色展示名（前端下拉用）
VOICE_NAMES = {
    "zh-CN-XiaoxiaoNeural": "晓晓（女·通用）",
    "zh-CN-XiaoyiNeural": "晓伊（女·温柔）",
    "zh-CN-XiaomoNeural": "晓墨（女·叙事）",
    "zh-CN-XiaoshuangNeural": "晓双（女·儿童）",
    "zh-CN-YunjianNeural": "云健（男·浑厚）",
    "zh-CN-YunxiNeural": "云希（男·清爽）",
    "zh-CN-YunyangNeural": "云扬（男·沉稳）",
    "zh-CN-YunfengNeural": "云枫（男·解说）",
}

# 业务别名 / 短名 → 完整音色名（旧流程常写 zh_female、female 这类短名）
VOICE_ALIASES = {
    "zh_female": "zh-CN-XiaoxiaoNeural",
    "zh-female": "zh-CN-XiaoxiaoNeural",
    "zh_male": "zh-CN-YunyangNeural",
    "zh-male": "zh-CN-YunyangNeural",
    "female": "zh-CN-XiaoxiaoNeural",
    "male": "zh-CN-YunyangNeural",
    "女": "zh-CN-XiaoxiaoNeural",
    "男": "zh-CN-YunyangNeural",
    "xiaoxiao": "zh-CN-XiaoxiaoNeural",
    "yunyang": "zh-CN-YunyangNeural",
}


def resolve_voice(voice: str | None) -> tuple[str, bool]:
    """归一化音色名。

    返回 (实际音色名, 是否回退默认)。非法/缺失音色回退默认并记降级日志，
    不再把短名直接甩给 edge 服务抛 Invalid voice。
    """
    raw = (voice or "").strip()
    if not raw:
        return DEFAULT_VOICE, True
    if raw in VOICE_DIRECTORY:
        return raw, False
    alias = VOICE_ALIASES.get(raw.lower()) or VOICE_ALIASES.get(raw)
    if alias:
        return alias, False
    # 含 Neural 的视为完整 edge 音色名，直接透传
    if "neural" in raw.lower():
        return raw, False
    logger.warning("非法音色 %r 不在音色字典，回退默认音色 %s", raw, DEFAULT_VOICE)
    return DEFAULT_VOICE, True


def edge_voice_list() -> list[dict]:
    """edge-tts 兜底引擎可用音色列表，供前端下拉。"""
    return [
        {"voice_id": vid, "name": VOICE_NAMES.get(vid, vid), "gender": gender}
        for vid, gender in VOICE_DIRECTORY.items()
    ]


class TTSError(RuntimeError):
    pass


def _import_edge_tts():
    """先尝试本地仓库，再退回已安装包。返回模块对象。"""
    from src.config import settings

    src = (getattr(settings, "EDGE_TTS_SRC", "") or "").strip()
    if src and os.path.isdir(src) and src not in sys.path:
        sys.path.insert(0, src)
    try:
        import edge_tts  # type: ignore

        return edge_tts
    except Exception as exc:  # noqa: BLE001
        raise TTSError(
            "无法导入 edge_tts，请确认 EDGE_TTS_SRC 指向 edge-tts/src，"
            f"或在后端 venv 里 pip install edge-tts。原始错误：{exc}"
        ) from exc


def check_env() -> dict:
    """自检：模块能否导入、默认音色、可选音色数量"""
    info = {"ok": True, "src": None, "voices": 0, "default_voice": None}
    from src.config import settings

    info["src"] = getattr(settings, "EDGE_TTS_SRC", "") or None
    info["default_voice"] = getattr(settings, "EDGE_TTS_VOICE", "") or DEFAULT_VOICE
    info["directory"] = VOICE_DIRECTORY
    info["aliases"] = VOICE_ALIASES
    info["resolved_default"], _ = resolve_voice(None)
    try:
        edge_tts = _import_edge_tts()
        info["version"] = getattr(edge_tts, "__version__", "unknown")
    except TTSError as exc:
        info["ok"] = False
        info["error"] = str(exc)
    return info


async def tts_generate(text: str, voice: str | None = None, out_path: str = "out.mp3",
                       rate: str | None = None, volume: str | None = None,
                       pitch: str | None = None) -> str:
    """把文本合成语音写入 out_path，返回实际文件路径。"""
    text = (text or "").strip()
    if not text:
        raise TTSError("配音文本为空")

    from src.config import settings

    voice, was_fallback = resolve_voice(voice or getattr(settings, "EDGE_TTS_VOICE", "") or "")
    if was_fallback:
        logger.info("TTS 使用默认音色兜底：%s", voice)
    rate = rate if rate is not None else (getattr(settings, "EDGE_TTS_RATE", "") or None)

    edge_tts = _import_edge_tts()

    target = Path(out_path)
    if target.suffix.lower() != ".mp3":
        target = target.with_suffix(".mp3")
    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        opts = {"rate": rate or "+0%"}
        if volume:
            opts["volume"] = volume
        if pitch:
            opts["pitch"] = pitch
        communicate = edge_tts.Communicate(text, voice, **opts)
        await communicate.save(str(target))
    except Exception as exc:  # noqa: BLE001
        raise TTSError(f"TTS 合成失败（音色 {voice}）：{exc}") from exc

    if not target.exists() or target.stat().st_size == 0:
        raise TTSError(f"TTS 输出为空：{target}")
    return str(target)


def tts_generate_sync(text: str, voice: str | None = None, out_path: str = "out.mp3", **kw) -> str:
    """同步封装，方便 CLI / 测试脚本调用
    __TTS_SYNC_LOOPGUARD_V1__: 已在事件循环内时改走独立线程, 避免 asyncio.run 嵌套"""
    import concurrent.futures
    try:
        _loop = asyncio.get_running_loop()
    except RuntimeError:
        _loop = None
    if _loop is None:
        return asyncio.run(tts_generate(text, voice=voice, out_path=out_path, **kw))
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as _ex:
        return _ex.submit(
            lambda: asyncio.run(tts_generate(text, voice=voice, out_path=out_path, **kw))
        ).result(timeout=120)
