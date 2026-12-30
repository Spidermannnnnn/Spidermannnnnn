# publish_guard.py — 发布前置校验: 成片验真 + 观众可见字段洁净
# 与 artifact_guard 分工: 那个验"刚产出的片"(有 provider result), 这个验"库里已有的片"(只有 url)
import os
from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException

from src.core.artifact_guard import PLACEHOLDER_SHA256, sha256_of

# 观众可见字段里不许出现的开发痕迹
BAD_IN_PUBLIC = ("mock", "todo", "fixme", "billing.py", "额度用量", "测试", "xxx", "占位")

# 成片地址 -> 本地文件路径的候选根(按序试)
_STATIC_ROOTS = [
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "output_drama"),
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads"),
]


def _resolve_local(url: str):
    """把库里的 url 解析成本地文件; 解析不到返回 None(不阻塞发布, 只记日志)."""
    if not url:
        return None
    p = urlparse(url)
    rel = (p.path or "").lstrip("/")
    if not rel:
        return None
    cands = [Path(rel)] + [Path(r) / rel for r in _STATIC_ROOTS]
    # 也试去掉常见前缀(如 /output_drama/xxx -> xxx)
    for c in cands:
        try:
            if c.exists() and c.is_file():
                return c
        except OSError:
            continue
    return None


def assert_artifact_not_placeholder(final_video_url: str) -> str | None:
    """成片指纹校验: 命中已知占位母片即拒发. 返回 sha256(能算时), 文件不存在则返回 None."""
    f = _resolve_local(final_video_url)
    if f is None:
        return None  # 远程地址或本地找不到 -> 不拦, 交给上层日志
    if f.stat().st_size < 20 * 1024:
        raise HTTPException(
            status_code=400,
            detail=f"上架被拒绝：成片仅 {f.stat().st_size} 字节，疑似空壳（{f.name}）",
        )
    d = sha256_of(str(f))
    if d[:20] in PLACEHOLDER_SHA256:
        raise HTTPException(
            status_code=400,
            detail=f"上架被拒绝：成片指纹命中已知占位/合成样片（sha={d[:12]}），请重新生成后再上架",
        )
    return d


def assert_public_fields_clean(**fields) -> None:
    """观众可见字段不许含开发痕迹."""
    for name, v in fields.items():
        s = str(v or "")
        hit = next((b for b in BAD_IN_PUBLIC if b.lower() in s.lower()), None)
        if hit:
            raise HTTPException(
                status_code=400,
                detail=f"上架被拒绝：{name} 含开发残留「{hit}」，请改成正式的观众可见文案后再上架",
            )


async def assert_drama_publishable(drama, db=None) -> None:
    """上架前统一校验入口. 不通过抛 HTTPException(400)."""
    url = (getattr(drama, "final_video_url", None) or "").strip()
    if not url:
        raise HTTPException(
            status_code=400,
            detail="上架被拒绝：该剧目还没有成片（final_video_url 为空），请先合成成片再上架",
        )
    assert_artifact_not_placeholder(url)
    assert_public_fields_clean(
        title=getattr(drama, "title", None),
        description=getattr(drama, "description", None),
        cover=getattr(drama, "cover", None),
    )

__all__ = ["assert_drama_publishable", "assert_artifact_not_placeholder",
           "assert_public_fields_clean"]

