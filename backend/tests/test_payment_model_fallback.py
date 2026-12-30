# -*- coding: utf-8 -*-
"""支付抽象 / 模型 mock 占位兜底对齐测试（不连库）。

覆盖本轮收口口径：
  - LLM helper：缺 Key 不抛 500，返回本地占位模板（含兜底横幅）；
  - 支付网关：provider 枚举收口 mock/wxpay/alipay，缺配置抛配置错误；
  - 视频 provider：registry 含 mock/local/api，缺 key 可判不可用；
  - 视觉审核：未配置 Key 时 configured() 返回 False。

跑:  .venv/Scripts/python.exe -m pytest -q tests/test_payment_model_fallback.py
"""
import pytest

from src.config import settings


# ─── LLM helper 兜底 ───
def test_llm_available_off_without_key(monkeypatch):
    from src.core import llm_helper
    monkeypatch.setattr(settings, "LLM_API_KEY", "", raising=False)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "", raising=False)
    ok, why = llm_helper.available()
    assert ok is False
    assert "未配置" in why


@pytest.mark.asyncio
async def test_llm_fallback_script_contains_banner(monkeypatch):
    from src.core import llm_helper
    monkeypatch.setattr(settings, "LLM_API_KEY", "", raising=False)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "", raising=False)
    out = await llm_helper.llm_generate_script("测试主题")
    assert isinstance(out, str) and out.strip()
    assert "本地兜底模板" in out


# ─── 支付网关 provider 枚举 ───
def test_payment_gateway_supported_providers():
    from src.core import payment_gateway
    assert set(payment_gateway.SUPPORTED) == {"mock", "wxpay", "alipay"}


def test_payment_gateway_current_provider_mock():
    from src.core import payment_gateway
    # 开发态 PAY_PROVIDER=mock，mock_enabled 取决于 PAY_MOCK_ENABLED 与非生产
    provider = payment_gateway.current_provider()
    assert provider in payment_gateway.SUPPORTED


def test_payment_gateway_unknown_provider_raises(monkeypatch):
    from src.core import payment_gateway
    monkeypatch.setattr(settings, "PAY_PROVIDER", "unionpay", raising=False)
    with pytest.raises(payment_gateway.PaymentConfigError):
        payment_gateway.current_provider()


# ─── 视频 provider registry ───
def test_video_provider_registry_covers_three():
    from src.core import video_provider
    assert set(video_provider._REGISTRY.keys()) == {"mock", "local", "local_wan", "api"}


def test_video_api_provider_unavailable_without_key(monkeypatch):
    from src.core import video_provider
    monkeypatch.setattr(settings, "VIDEO_API_BASE", "", raising=False)
    monkeypatch.setattr(settings, "VIDEO_API_KEY", "", raising=False)
    ok, why = video_provider.ApiProvider().available()
    assert ok is False
    assert "VIDEO_API" in why


# ─── 视觉审核未配置兜底 ───
def test_moderation_configured_off_without_key(monkeypatch):
    from src.core import volc_moderation
    monkeypatch.setattr(settings, "MODERATION_VISION_KEY", "", raising=False)
    monkeypatch.setattr(settings, "VOLC_ARK_KEY", "", raising=False)
    ok, why = volc_moderation.configured()
    assert ok is False
    assert "未配置" in why


# ─── TTS 选择收口：本地未就绪回退 edge ───
def test_tts_auto_fallback_to_edge(monkeypatch, tmp_path):
    from src.infer import voice
    # 本地 CosyVoice3 未就绪（默认关闭）
    monkeypatch.setattr(settings, "TTS_PROVIDER", "auto", raising=False)
    monkeypatch.setattr(settings, "COSYVOICE_ENABLED", False, raising=False)

    captured = {}

    def _fake_edge(text, voice, out_path):
        captured["text"] = text
        captured["voice"] = voice
        return out_path

    monkeypatch.setattr(voice, "_edge_synthesize", _fake_edge)
    out_path = str(tmp_path / "tts.mp3")
    path, provider = voice.tts_synthesize("测试配音", out_path=out_path)
    assert provider == "edge"
    assert path == out_path
    assert captured["text"] == "测试配音"


def test_tts_explicit_cosyvoice_unavailable_raises(monkeypatch, tmp_path):
    from src.infer import voice
    monkeypatch.setattr(settings, "TTS_PROVIDER", "cosyvoice", raising=False)
    monkeypatch.setattr(settings, "COSYVOICE_ENABLED", False, raising=False)
    with pytest.raises(RuntimeError, match="未就绪"):
        voice.tts_synthesize("测试", out_path=str(tmp_path / "a.mp3"))


# ─── CosyVoice3 HTTP 客户端：探活可达 / 合成落盘（mock requests） ───
def test_cosyvoice_check_env_reachable(monkeypatch):
    from src.infer import cosyvoice
    monkeypatch.setattr(settings, "COSYVOICE_ENABLED", True, raising=False)
    monkeypatch.setattr(settings, "COSYVOICE_BASE_URL", "http://127.0.0.1:8190", raising=False)

    class _Resp:
        def raise_for_status(self):
            pass

    monkeypatch.setattr(cosyvoice.requests, "get", lambda url, timeout: _Resp(), raising=False)
    info = cosyvoice.check_env()
    assert info["ok"] is True
    assert info["base_url"] == "http://127.0.0.1:8190"


def test_cosyvoice_tts_infer_writes_file(monkeypatch, tmp_path):
    from src.infer import cosyvoice
    monkeypatch.setattr(settings, "COSYVOICE_ENABLED", True, raising=False)
    monkeypatch.setattr(settings, "COSYVOICE_BASE_URL", "http://127.0.0.1:8190", raising=False)

    captured = {}

    class _Resp:
        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size=8192):
            yield b"RIFF----WAVE"

    def _fake_post(url, json, timeout, stream):
        captured["url"] = url
        captured["json"] = json
        return _Resp()

    monkeypatch.setattr(cosyvoice.requests, "get", lambda url, timeout: _Resp(), raising=False)
    monkeypatch.setattr(cosyvoice.requests, "post", _fake_post, raising=False)

    out = str(tmp_path / "cv.wav")
    path = cosyvoice.tts_infer("测试配音", out)
    assert path == out
    assert captured["json"]["input"] == "测试配音"
    assert captured["json"]["response_format"] == "wav"
    with open(out, "rb") as f:
        assert f.read() == b"RIFF----WAVE"


# ─── 云端视频 ApiProvider：方舟异步任务链路（提交→轮询→下载，mock httpx） ───
def _fake_ark_client(post_payload, poll_sequence, video_bytes=b"\x00\x00\x18ftypmp42"):
    state = {"poll": 0}

    class _Resp:
        def __init__(self, payload, text=""):
            self._payload = payload
            self.text = text

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    class _Stream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_bytes(self):
            yield video_bytes

    class _Client:
        def __init__(self, timeout=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, json=None, headers=None):
            return _Resp(post_payload)

        def get(self, url, headers=None):
            idx = min(state["poll"], len(poll_sequence) - 1)
            state["poll"] += 1
            return _Resp(poll_sequence[idx])

        def stream(self, method, url):
            return _Stream()

    return _Client, state


def test_api_provider_async_success(monkeypatch, tmp_path):
    import httpx
    from pathlib import Path
    from src.core import video_provider

    monkeypatch.setattr(settings, "VIDEO_API_BASE", "https://ark.example/api/v3", raising=False)
    monkeypatch.setattr(settings, "VIDEO_API_KEY", "ak-test", raising=False)
    monkeypatch.setattr(settings, "VIDEO_API_MODEL", "seedance-2.5", raising=False)
    monkeypatch.setattr(settings, "VIDEO_POLL_INTERVAL", 0.0, raising=False)
    monkeypatch.setattr(settings, "VIDEO_POLL_TIMEOUT", 30.0, raising=False)
    monkeypatch.setattr(video_provider.time, "sleep", lambda *_: None)

    poll_seq = [
        {"status": "running"},
        {"status": "succeeded", "content": {"video_url": "https://x/v.mp4"}},
    ]
    FakeClient, state = _fake_ark_client({"id": "task-001"}, poll_seq)
    monkeypatch.setattr(httpx, "Client", FakeClient)

    result = video_provider.ApiProvider().generate(prompt="一只猫打哈欠", duration=5, aspect="9:16")
    assert result.provider == "api"
    assert result.meta["task_id"] == "task-001"
    assert state["poll"] == 2
    assert Path(result.path).exists()
    assert result.meta["ref"] is False


def test_api_provider_async_failure_raises(monkeypatch):
    import httpx
    from src.core import video_provider

    monkeypatch.setattr(settings, "VIDEO_API_BASE", "https://ark.example/api/v3", raising=False)
    monkeypatch.setattr(settings, "VIDEO_API_KEY", "ak-test", raising=False)
    monkeypatch.setattr(settings, "VIDEO_POLL_INTERVAL", 0.0, raising=False)
    monkeypatch.setattr(settings, "VIDEO_POLL_TIMEOUT", 30.0, raising=False)
    monkeypatch.setattr(video_provider.time, "sleep", lambda *_: None)

    poll_seq = [{"status": "failed", "error": "prompt 违规"}]
    FakeClient, _ = _fake_ark_client({"id": "task-002"}, poll_seq)
    monkeypatch.setattr(httpx, "Client", FakeClient)

    with pytest.raises(RuntimeError, match="failed"):
        video_provider.ApiProvider().generate(prompt="x", duration=5)
