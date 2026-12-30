"""画面级审核：文本敏感词 + 抽帧技术校验 + 可插拔模型审核。

三层，缺一层都算"没审"：
  1. 文本层：台词/提示词过敏感词库（复用已有 sensitive_filter）
  2. 画面层：抽 3 帧看黑屏/纯色/极短，这一类问题平台侧一定驳回
  3. 模型层：接视觉审核 API（火山/腾讯），没配 key 就明确标记 unverified，
     绝不假装"已审核通过"——这是合规红线，不能靠默认值糊过去。
"""
from __future__ import annotations

import base64
import logging
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from src.config import settings

logger = logging.getLogger(__name__)


@dataclass
class FrameStat:
    path: str
    luma: float
    std: float


@dataclass
class ModerationResult:
    provided: bool = False          # 是否真的调用了模型审核
    passed: bool | None = None      # None = 未审核
    labels: list[str] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    frames: list[FrameStat] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "provided": self.provided, "passed": self.passed, "labels": self.labels,
            "issues": self.issues,
            "frames": [{"luma": round(f.luma, 1), "std": round(f.std, 1)} for f in self.frames],
        }


def _ffmpeg() -> str:
    return getattr(settings, "FFMPEG_BIN", None) or "ffmpeg"


def extract_frames(video: str, count: int = 3) -> list[FrameStat]:
    """按时间比例抽帧并算亮度/方差；不依赖 cv2，PIL 就够。"""
    out: list[FrameStat] = []
    tmp = Path(tempfile.mkdtemp(prefix="mod_"))
    try:
        from src.core.timeline_compose import probe

        dur = probe(video).get("duration") or 0.0
    except Exception:  # noqa: BLE001
        dur = 0.0
    if dur <= 0:
        return out

    from PIL import Image, ImageStat

    for i in range(count):
        t = dur * (0.2 + 0.6 * (i / max(1, count - 1)))
        jpg = tmp / f"f{i}.jpg"
        proc = subprocess.run(
            [_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}",
             "-i", video, "-frames:v", "1", "-q:v", "3", str(jpg)],
            capture_output=True,
        )
        if proc.returncode != 0 or not jpg.exists():
            continue
        img = Image.open(jpg).convert("L")
        stat = ImageStat.Stat(img)
        out.append(FrameStat(path=str(jpg), luma=float(stat.mean[0]), std=float(stat.stddev[0])))
    return out


async def moderate_text(texts: list[str]) -> list[dict]:
    """敏感词命中：一次加载词库，逐条子串匹配（词库为空时等于没命中）。"""
    from src.core.sensitive_filter import load_sensitive_words

    words = [w for w in (await load_sensitive_words() or []) if w and w.strip()]
    if not words:
        return []
    issues = []
    for t in texts:
        if not (t or "").strip():
            continue
        low = t.lower()
        hit = next((w for w in words if w.lower() in low), None)
        if hit:
            issues.append({"level": "major", "code": "sensitive_text",
                           "message": f"台词/提示词命中敏感词「{hit}」"})
            break
    return issues


def _api_audit(frames: list[FrameStat]) -> tuple[bool | None, list[str], list[dict]]:
    """视觉审核：优先 OpenAI 兼容视觉端点（智谱/火山），其次通用 HTTP 网关。

    视觉端点走 `volc_moderation.audit_frames`（两家请求格式一致）；通用网关约定
    POST {base}/audit → {labels:[...], suggestion: pass|review|block}，
    这样换供应商只需要换一个函数，不用改审核链路。
    """
    from src.core import volc_moderation

    if volc_moderation.configured()[0] and frames:
        return volc_moderation.audit_frames([f.path for f in frames], "分辨率已压缩，按画面内容判断。")

    base = getattr(settings, "MODERATION_API_BASE", "") or ""
    key = getattr(settings, "MODERATION_API_KEY", "") or ""
    if not base or not key or not frames:
        return None, [], []

    import httpx

    payload = {
        "images": [base64.b64encode(Path(f.path).read_bytes()).decode() for f in frames],
    }
    try:
        with httpx.Client(timeout=30) as c:
            r = c.post(base.rstrip("/") + "/audit", json=payload,
                       headers={"Authorization": f"Bearer {key}"})
            r.raise_for_status()
            data = r.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("[moderation] 审核 API 调用失败: %s", exc)
        return None, [], [{"level": "warn", "code": "moderation_api_error",
                           "message": f"审核 API 调用失败：{str(exc)[:60]}"}]

    suggestion = (data.get("suggestion") or "").lower()
    labels = [str(x) for x in (data.get("labels") or [])]
    if suggestion in {"block", "reject"}:
        return False, labels, [{"level": "major", "code": "moderation_blocked",
                                "message": f"模型审核不通过：{', '.join(labels) or 'blocked'}"}]
    if suggestion == "review" or data.get("review"):
        return False, labels, [{"level": "warn", "code": "moderation_review",
                                "message": f"模型审核建议人工复核：{', '.join(labels) or 'review'}"}]
    return True, labels, []


def moderate_video(path: str) -> ModerationResult:
    res = ModerationResult()
    if not path:
        return res
    res.frames = extract_frames(path)
    if not res.frames:
        res.issues.append({"level": "major", "code": "no_frame",
                           "message": "抽帧失败，无法完成画面审核"})
        return res

    for f in res.frames:
        if f.luma < 16:
            res.issues.append({"level": "major", "code": "frame_black",
                               "message": f"画面过暗/黑屏（亮度 {f.luma:.0f}）"})
            break
    for f in res.frames:
        if f.std < 6:
            res.issues.append({"level": "major", "code": "frame_flat",
                               "message": "画面接近纯色，疑似没有真实内容"})
            break

    passed, labels, issues = _api_audit(res.frames)
    res.passed = passed
    res.provided = passed is not None
    res.labels = labels
    res.issues.extend(issues)
    if passed is None and not any(i["code"] == "moderation_api_error" for i in res.issues):
        res.issues.append({"level": "warn", "code": "moderation_unverified",
                           "message": "未配置视觉审核 API，画面仅做了技术校验（黑屏/纯色）"})
    return res
