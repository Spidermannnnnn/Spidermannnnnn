# artifact_guard.py — 产物验真闸门: 挡住占位/合成样片, 防止假片子被当成成片交付并扣费
import hashlib, os
from pathlib import Path

# 已知占位片指纹(ffmpeg testsrc2 母片), 命中即判无效
PLACEHOLDER_SHA256 = {
    "67cd39d6b58b3bd55eea",   # 前缀: 877661 那批
    "9ebbfe77416b7f6845da",   # 前缀: 878079 那批
}

class PlaceholderArtifact(Exception):
    pass

def sha256_of(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def assert_deliverable(result, path, *, allow_synthetic: bool = False) -> str:
    """返回 sha256; 判定为占位/合成样片则抛 PlaceholderArtifact。

    三重校验: ① provider 自报 synthetic ② sha256 命中已知占位母片
              ③ 文件过小(<20KB) 视为空壳
    """
    meta = getattr(result, "meta", None) or {}
    if meta.get("synthetic") and not allow_synthetic:
        raise PlaceholderArtifact(
            f"provider={getattr(result,'provider','?')} 返回的是合成样片"
            f"({meta.get('label') or '非真实AI生成'})，拒绝交付并拒绝扣费"
        )
    p = Path(path)
    if not p.exists() or p.stat().st_size <= 0:
        raise PlaceholderArtifact("产物不存在或为空")
    if p.stat().st_size < 20 * 1024:
        raise PlaceholderArtifact(f"产物仅 {p.stat().st_size} 字节，疑似空壳")
    digest = sha256_of(p)
    if digest[:20] in PLACEHOLDER_SHA256 and not allow_synthetic:
        raise PlaceholderArtifact(
            f"产物指纹命中已知占位母片(sha={digest[:12]})，拒绝交付"
        )
    return digest
