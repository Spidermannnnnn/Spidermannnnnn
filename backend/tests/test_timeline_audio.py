"""多轨音频（BGM / 音效）合成链路单测。"""
from pathlib import Path

from src.core.timeline_compose import _clamp_vol, merge_config
from src.tasks.timeline_task import _prepare_tracks


def test_merge_config_keeps_audio_tracks():
    cfg = merge_config({"audio_tracks": [{"type": "sfx", "url": "https://x/bang.mp3"}]})
    assert cfg["audio_tracks"][0]["type"] == "sfx"
    # 缺省兜底仍在
    assert cfg["bgm"]["volume"] == 0.3


def test_prepare_tracks_falls_back_to_legacy_bgm(tmp_path: Path):
    bgm = tmp_path / "bgm.mp3"
    bgm.write_bytes(b"x")
    cfg = {"bgm": {"url": str(bgm), "volume": 0.25}, "audio_tracks": []}
    tracks = _prepare_tracks(cfg, tmp_path)
    assert len(tracks) == 1
    assert tracks[0]["type"] == "bgm"
    assert tracks[0]["volume"] == 0.25
    assert tracks[0]["loop"] is True


def test_prepare_tracks_skips_empty_url_and_normalizes(tmp_path: Path):
    sfx = tmp_path / "bang.mp3"
    sfx.write_bytes(b"x")
    cfg = {"audio_tracks": [
        {"type": "sfx", "url": "", "volume": 1.2},
        {"type": "sfx", "url": str(sfx), "volume": 0.8, "start": "2", "end": "5",
         "fade_in": "0.5", "fade_out": "1", "loop": False},
    ]}
    tracks = _prepare_tracks(cfg, tmp_path)
    assert len(tracks) == 1
    tr = tracks[0]
    assert tr["start"] == 2.0 and tr["end"] == 5.0
    assert tr["fade_in"] == 0.5 and tr["fade_out"] == 1.0
    assert tr["loop"] is False


def test_clamp_volume():
    assert _clamp_vol(1.5) == 1.0
    assert _clamp_vol(-1) == 0.0
    assert _clamp_vol(None) == 0.3
    assert _clamp_vol(0.4) == 0.4
