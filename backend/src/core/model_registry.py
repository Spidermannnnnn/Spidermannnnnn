"""模型池注册表：把「通道 Provider」与「具体模型 ID」解耦。

背景：此前模型绑定在 Provider 级别（api 通道只挂单一 VIDEO_API_MODEL），
节点上无法按模型选择。这里用一份数据驱动的注册表，把每个可选模型声明为：
  - provider_kind：走哪条底层通道（mock / local / local_wan / api）
  - modality：text2video / image2video / text2image / audio_driven / tts
  - task：底层推理任务（t2v / i2v / ti2v / audio / tts）

可用性不在这里硬编码：本地通道看 settings 开关与权重，云端看 base/key 是否配置，
最终由 `video_provider.provider_health` 探测结果合并。注册表只负责「有哪些模型、
归属哪条通道、支持什么模态、默认参数是什么」。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# 模态常量（与前端下拉口径对齐）
MOD_TEXT2VIDEO = "text2video"      # 文生视频
MOD_IMAGE2VIDEO = "image2video"     # 图生视频（参考图驱动）
MOD_TEXT2IMAGE = "text2image"        # 文生图
MOD_AUDIO_DRIVEN = "audio_driven"    # 音频/口型驱动数字人
MOD_TTS = "tts"                      # 语音合成

# 通道常量（与 video_provider._REGISTRY 的 key 对齐）
P_MOCK = "mock"
P_LOCAL = "local"
P_LOCAL_WAN = "local_wan"
P_API = "api"


@dataclass(frozen=True)
class ModelSpec:
    """单个可选模型的静态声明。"""

    model_id: str
    label: str
    vendor: str
    provider_kind: str
    modality: str
    task: str                                   # t2v / i2v / ti2v / audio / tts
    enabled_default: bool = True                # 是否在池中注册展示（不代表当前可用）
    note: str = ""
    # 预计生成耗时（秒，经验值）：用于出片前的成本/耗时对比，非真实 SLA
    est_seconds: int = 60
    default_params: dict[str, Any] = field(default_factory=dict)


# ---------------- 内置模型池 ----------------
# 云端多模型共用 api 通道（方舟异步协议）；模型差异落在 payload.model 与备注。
# 需要独立 endpoint 的厂商（可灵/Vidu 等）先占位，接入时在 ApiProvider 增加按
# model_id 解析 base/key 的分支即可，上层路由无需改动。
MODELS: list[ModelSpec] = [
    # ---- 本地扩散视频：Wan2.2-5B ----
    ModelSpec(
        model_id="wan2.2-t2v-5b", label="Wan2.2-5B 文生视频", vendor="本地 Wan2.2",
        provider_kind=P_LOCAL_WAN, modality=MOD_TEXT2VIDEO, task="t2v",
        est_seconds=150,
        note="本地扩散模型，数据不出域；需下载权重且显存/内存达标",
    ),
    ModelSpec(
        model_id="wan2.2-i2v-5b", label="Wan2.2-5B 图生视频", vendor="本地 Wan2.2",
        provider_kind=P_LOCAL_WAN, modality=MOD_IMAGE2VIDEO, task="i2v",
        est_seconds=150,
        note="以角色/场景参考图为起始帧驱动",
    ),
    ModelSpec(
        model_id="wan2.2-ti2v-5b", label="Wan2.2-5B 文生/图生混合", vendor="本地 Wan2.2",
        provider_kind=P_LOCAL_WAN, modality=MOD_TEXT2VIDEO, task="ti2v",
        est_seconds=150,
        note="提示词与参考图同时参与（ti2v）",
    ),
    # ---- 本地数字人：音频/口型驱动 ----
    ModelSpec(
        model_id="musetalk-portrait", label="MuseTalk 口播数字人", vendor="本地 MuseTalk",
        provider_kind=P_LOCAL, modality=MOD_AUDIO_DRIVEN, task="audio",
        est_seconds=90,
        note="台词 → TTS → 口型对齐；必须提供角色正面参考图",
    ),
    # ---- 云端视频：火山方舟 Seedance ----
    ModelSpec(
        model_id="seedance-2.5", label="Seedance 2.5（方舟）", vendor="火山方舟",
        provider_kind=P_API, modality=MOD_TEXT2VIDEO, task="t2v",
        est_seconds=60,
        default_params={"resolution": "720p", "generate_audio": False},
        note="云端异步任务：提交 → 轮询 → 下载；参考图需公网可达",
    ),
    ModelSpec(
        model_id="seedance-2.5-i2v", label="Seedance 2.5 图生视频（方舟）", vendor="火山方舟",
        provider_kind=P_API, modality=MOD_IMAGE2VIDEO, task="i2v",
        est_seconds=60,
        default_params={"resolution": "720p", "generate_audio": False},
        note="以参考图为首帧生成视频",
    ),
    # ---- 云端占位通道：接入时补独立 endpoint ----
    ModelSpec(
        model_id="kling-v2", label="可灵 Kling V2（占位）", vendor="快手",
        provider_kind=P_API, modality=MOD_TEXT2VIDEO, task="t2v", enabled_default=False,
        note="占位模型；接入需配置独立 endpoint 与密钥，当前不在可选池",
    ),
    ModelSpec(
        model_id="vidu-q1", label="Vidu Q1（占位）", vendor="生数科技",
        provider_kind=P_API, modality=MOD_TEXT2VIDEO, task="t2v", enabled_default=False,
        note="占位模型；接入需独立 endpoint",
    ),
    ModelSpec(
        model_id="wanx-2.1", label="万相 Wanx 2.1（占位）", vendor="阿里云",
        provider_kind=P_API, modality=MOD_TEXT2VIDEO, task="t2v", enabled_default=False,
        note="占位模型；接入需独立 endpoint",
    ),
    # ---- 图像模型占位（文生图）----
    ModelSpec(
        model_id="sd-xl-local", label="SD-XL 本地文生图（占位）", vendor="本地 SD",
        provider_kind=P_LOCAL_WAN, modality=MOD_TEXT2IMAGE, task="t2i", enabled_default=False,
        note="占位图像模型；本地图像生成链路尚未接入",
    ),
]


def all_specs() -> list[ModelSpec]:
    return list(MODELS)


def get_spec(model_id: str | None) -> ModelSpec | None:
    if not model_id:
        return None
    mid = (model_id or "").strip()
    for spec in MODELS:
        if spec.model_id == mid:
            return spec
    return None


def resolve_provider_kind(model_id: str | None) -> str | None:
    """按模型 ID 回到底层通道；找不到返回 None，由上层回退 auto。"""
    spec = get_spec(model_id)
    return spec.provider_kind if spec else None


def list_models(
    provider_kind: str | None = None,
    modality: str | None = None,
    include_disabled: bool = False,
) -> list[ModelSpec]:
    out: list[ModelSpec] = []
    for spec in MODELS:
        if not include_disabled and not spec.enabled_default:
            continue
        if provider_kind and spec.provider_kind != provider_kind:
            continue
        if modality and spec.modality != modality:
            continue
        out.append(spec)
    return out


def describe_models(health: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """把注册表与通道健康探测合并成前端可直接消费的清单。

    health 来自 video_provider.provider_health()，形如
    {"api": {"available": True, "reason": "ok"}, ...}。
    某模型当前是否可用 = 其所属通道在 health 里 available=True。
    """
    health = health or {}
    rows: list[dict[str, Any]] = []
    for spec in list_models(include_disabled=False):
        h = health.get(spec.provider_kind, {})
        available = bool(h.get("available", False))
        reason = h.get("reason", "")
        rows.append({
            "model_id": spec.model_id,
            "label": spec.label,
            "vendor": spec.vendor,
            "provider_kind": spec.provider_kind,
            "modality": spec.modality,
            "task": spec.task,
            "available": available,
            "reason": reason,
            "note": spec.note,
            "est_seconds": spec.est_seconds,
            "default_params": spec.default_params,
        })
    return rows


__all__ = [
    "ModelSpec", "MODELS", "MOD_TEXT2VIDEO", "MOD_IMAGE2VIDEO", "MOD_TEXT2IMAGE",
    "MOD_AUDIO_DRIVEN", "MOD_TTS", "P_MOCK", "P_LOCAL", "P_LOCAL_WAN", "P_API",
    "all_specs", "get_spec", "resolve_provider_kind", "list_models", "describe_models",
]
