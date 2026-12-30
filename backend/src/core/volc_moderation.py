"""视觉审核适配器：把抽帧交给任意 OpenAI 兼容的视觉大模型判风险，输出统一结论。

两套后端，同一套请求与解析：
1) `MODERATION_VISION_*`：通用 OpenAI 兼容视觉端点。推荐智谱 BigModel 的免费模型
   `glm-4.6v-flash`（输入输出全免费），base `https://open.bigmodel.cn/api/paas/v4`。
2) `VOLC_ARK_*`：火山方舟（base `https://ark.cn-beijing.volces.com/api/v3`，model 填视觉接入点 ID）。

为什么不用 veImageX 智能审核：那套要 ServiceId + 先把图上传图片服务再查任务，对「预审」太重。

约定返回：{"risk": "none|low|medium|high", "labels": [...], "reason": "..."}
映射：none/low → pass；medium → review（人工复核）；high → block。
"""
from __future__ import annotations

import base64
import json
import logging
import re
from pathlib import Path

from src.config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "你是短视频平台的内容安全审核员。你会收到视频抽帧图片。"
    "请判断画面是否存在：涉黄色情、血腥暴力、涉政敏感、未成年人不良、"
    "违法违规、令人极度不适、画面里的大字广告或联系方式。"
    "只输出 JSON，不要解释，格式："
    '{"risk":"none|low|medium|high","labels":["命中的风险类别"],"reason":"一句话说明"}'
)

GLM_DEFAULT_BASE = "https://open.bigmodel.cn/api/paas/v4"
GLM_DEFAULT_MODEL = "glm-4.6v-flash"


def _profile() -> tuple[str, str, str, str]:
    """返回 (provider, base, key, model)；未配置时 key 为空。"""
    vkey = (getattr(settings, "MODERATION_VISION_KEY", "") or "").strip()
    if vkey:
        base = (getattr(settings, "MODERATION_VISION_BASE", "") or GLM_DEFAULT_BASE).strip()
        model = (getattr(settings, "MODERATION_VISION_MODEL", "") or GLM_DEFAULT_MODEL).strip()
        name = (getattr(settings, "MODERATION_VISION_PROVIDER", "") or "zhipu").strip()
        return name, base, vkey, model

    akey = (getattr(settings, "VOLC_ARK_KEY", "") or "").strip()
    if akey:
        return ("volc-ark",
                (getattr(settings, "VOLC_ARK_BASE", "") or "https://ark.cn-beijing.volces.com/api/v3").strip(),
                akey,
                (getattr(settings, "VOLC_ARK_VISION_MODEL", "") or "").strip())
    return "none", "", "", ""


def provider_name() -> str:
    return _profile()[0]


def configured() -> tuple[bool, str]:
    name, base, key, model = _profile()
    if not key:
        return False, "未配置视觉审核端点（MODERATION_VISION_KEY 或 VOLC_ARK_KEY 为空）"
    if not base:
        return False, f"{name} 的 base URL 为空"
    if not model:
        return False, f"{name} 的模型 ID 为空"
    return True, name


def _data_uri(path: str) -> str:
    data = Path(path).read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def _parse(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return {"risk": "medium", "labels": ["unparsable"], "reason": text[:80]}
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {"risk": "medium", "labels": ["unparsable"], "reason": text[:80]}
    risk = str(obj.get("risk") or "medium").lower()
    if risk not in {"none", "low", "medium", "high"}:
        risk = "medium"
    return {"risk": risk,
            "labels": [str(x) for x in (obj.get("labels") or [])][:6],
            "reason": str(obj.get("reason") or "")[:200]}


def audit_frames(frames: list[str], max_side_note: str = "") -> tuple[bool | None, list[str], list[dict]]:
    """返回 (passed, labels, issues)。未配置返回 (None, [], [])，由上层记 unverified。"""
    ok, why = configured()
    if not ok:
        logger.info("[vision-audit] 未启用：%s", why)
        return None, [], []
    if not frames:
        return None, [], []

    import httpx

    name, base, key, model = _profile()
    base = base.rstrip("/")

    content: list[dict] = [{"type": "text", "text": "以下是同一镜头按时间顺序抽取的帧。" + max_side_note}]
    for f in frames[:4]:
        content.append({"type": "image_url", "image_url": {"url": _data_uri(f)}})

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        "temperature": 0.1,
        "max_tokens": 300,
    }
    try:
        with httpx.Client(timeout=45) as c:
            r = c.post(f"{base}/chat/completions", json=payload,
                       headers={"Authorization": f"Bearer {key}"})
            r.raise_for_status()
            data = r.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("[vision-audit] %s 审核调用失败: %s", name, exc)
        return None, [], [{"level": "warn", "code": "moderation_api_error",
                           "message": f"{name} 审核调用失败：{str(exc)[:60]}"}]

    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None, [], [{"level": "warn", "code": "moderation_api_error",
                           "message": f"{name} 返回结构异常"}]

    verdict = _parse(text if isinstance(text, str) else json.dumps(text, ensure_ascii=False))
    labels = verdict["labels"]
    if verdict["risk"] == "high":
        return False, labels, [{"level": "major", "code": "moderation_blocked",
                                "message": f"{name} 判定高风险：{verdict['reason'] or ','.join(labels)}"}]
    if verdict["risk"] == "medium":
        return False, labels, [{"level": "warn", "code": "moderation_review",
                                "message": f"{name} 建议人工复核：{verdict['reason'] or ','.join(labels)}"}]
    return True, labels, []
