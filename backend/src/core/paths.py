# -*- coding: utf-8 -*-
"""★ 刀202/203: 全项目唯一的 URL ↔ 盘 映射层
   昨晚 94% 缺片 /uploads/shots/... 就是因为没有这文件, 到处 os.path.join(_BE, url.lstrip('/'))
   规矩: 路由/服务里一律不准再出现 join(backend_root, output_url) —— 只准调 resolve_artifact
"""
from __future__ import annotations

import glob
import os
from functools import lru_cache

# 这文件在 backend/src/core/paths.py → parents[2] == backend/
_BACKEND_ROOT = os.path.normpath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# 真根候选: 你那个 2b63140a...mp4 藏在哪一层, 这儿必须有一行能罩住
_ROOTS: tuple[str, ...] = (
    _BACKEND_ROOT,
    os.path.join(_BACKEND_ROOT, "output_drama"),
    os.path.join(_BACKEND_ROOT, "storage"),
    os.path.join(_BACKEND_ROOT, "data"),
    os.path.join(_BACKEND_ROOT, "uploads"),
    os.path.join(os.path.dirname(_BACKEND_ROOT), "output_drama"),   # 万一出片目录跟 backend 平级
    os.path.join(os.path.dirname(_BACKEND_ROOT), "storage"),
)


@lru_cache(maxsize=1)
def backend_root() -> str:
    return _BACKEND_ROOT


def output_dir(*sub: str) -> str:
    """集数目录的统一出处 —— 缺口6: 14 只崽该进 output_drama/ep1/ 就靠它"""
    p = os.path.join(_BACKEND_ROOT, "output_drama", *[s.strip("/\\") for s in sub])
    os.makedirs(p, exist_ok=True)
    return p


def url_for(abs_path: str) -> str:
    """盘 → URL (入库只存这个)"""
    rel = os.path.relpath(os.path.normpath(abs_path), _BACKEND_ROOT).replace(os.sep, "/")
    return "/" + rel.lstrip("/")


def resolve_artifact(url_or_path: str | None) -> str | None:
    """URL/相对路径 → 盘上真身。★ 找不到就返回 None, 绝不返回拼出来但不存在的假路径"""
    if not url_or_path:
        return None
    candidate = str(url_or_path).strip()
    if not candidate:
        return None

    # ① 已经是真身
    if os.path.isfile(candidate):
        return os.path.normpath(candidate)

    tail = candidate.lstrip("/")
    # ② 剥掉可能的 "/output_drama/" 前缀重复, 统一成相对 backend 的路径
    tails = {tail}
    for marker in ("output_drama/", "uploads/", "storage/", "data/"):
        idx = tail.find(marker)
        if idx >= 0:
            tails.add(tail[idx:])
    base = os.path.basename(tail)

    # ③ 根 × 尾巴 穷举(不含 glob, 快路径)
    for root in _ROOTS:
        for t in tails:
            p = os.path.join(root, t)
            if os.path.isfile(p):
                return os.path.normpath(p)
        # output_drama 根下直接按文件名找(崽从 ep1 挪出去过的情况)
        p = os.path.join(root, base)
        if os.path.isfile(p):
            return os.path.normpath(p)

    # ④ 兜底: 真根下按文件名 glob 一层(只一层, 别全盘扫)
    for root in _ROOTS:
        if not os.path.isdir(root):
            continue
        hits = glob.glob(os.path.join(root, "**", base), recursive=True)
        hits = [h for h in hits if os.path.isfile(h)]
        if hits:
            return os.path.normpath(sorted(hits, key=os.path.getmtime, reverse=True)[0])

    return None   # ← ★ 这儿返回 None, 上层 raise GHOST_ARTIFACT 409, 不许再假 done


def probe_roots() -> list[str]:
    """healthz 用: 哪些根真在盘上"""
    return [r for r in _ROOTS if os.path.isdir(r)]


__all__ = ["backend_root", "output_dir", "url_for", "resolve_artifact", "probe_roots", "_ROOTS"]
