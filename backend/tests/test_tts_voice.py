# -*- coding: utf-8 -*-
"""TTS 音色字典 / 别名归一 / 非法音色兜底 单测。"""
import pathlib
import sys

BACKEND = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from src.infer.edge_tts import (DEFAULT_VOICE, VOICE_ALIASES, VOICE_DIRECTORY,
                                 resolve_voice)


def test_empty_falls_back_to_default():
    voice, fallback = resolve_voice(None)
    assert voice == DEFAULT_VOICE and fallback is True
    voice, fallback = resolve_voice("")
    assert voice == DEFAULT_VOICE and fallback is True


def test_direct_directory_name_passes_through():
    voice, fallback = resolve_voice("zh-CN-YunxiNeural")
    assert voice == "zh-CN-YunxiNeural" and fallback is False


def test_alias_normalizes():
    assert resolve_voice("zh_female")[0] == "zh-CN-XiaoxiaoNeural"
    assert resolve_voice("zh_male")[0] == "zh-CN-YunyangNeural"
    assert resolve_voice("female")[0] == "zh-CN-XiaoxiaoNeural"
    assert resolve_voice("male")[0] == "zh-CN-YunyangNeural"
    # 大小写不敏感别名
    assert resolve_voice("ZH_Female")[0] == "zh-CN-XiaoxiaoNeural"


def test_illegal_short_name_falls_back():
    voice, fallback = resolve_voice("zh_female_typo")
    assert voice == DEFAULT_VOICE and fallback is True
    voice, fallback = resolve_voice("some-weird-voice")
    assert voice == DEFAULT_VOICE and fallback is True


def test_full_neural_name_passes_through():
    voice, fallback = resolve_voice("zh-CN-CustomNeural")
    assert voice == "zh-CN-CustomNeural" and fallback is False


def test_alias_keys_map_to_real_directory():
    for voice in VOICE_ALIASES.values():
        assert voice in VOICE_DIRECTORY


def test_edge_voice_list_shape():
    from src.infer.edge_tts import edge_voice_list

    items = edge_voice_list()
    assert items
    for it in items:
        assert set(it.keys()) >= {"voice_id", "name", "gender"}
        assert it["voice_id"] in VOICE_DIRECTORY
