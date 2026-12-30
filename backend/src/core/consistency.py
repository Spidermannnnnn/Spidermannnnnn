"""素材一致性指纹与跨剧目比对（P3-3）。

指纹基于归一化后的参考图 URL、三视图、种子、名称与描述生成；比对结果给
相似度与分级，供跨剧目复用前判断「是否同一个角色/场景」。这是启发式判定，
不替代人脸/特征向量精排，高风险复用仍需人工确认。
"""
from __future__ import annotations

import json
from typing import Any


def _as_list(value: Any) -> list[str]:
    """把 ref_images 兼容成列表：历史数据可能存 JSON 字符串，也可能已是列表。"""
    if isinstance(value, list):
        return [str(x) for x in value if x]
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(x) for x in parsed if x]
        except (ValueError, TypeError):
            return []
    return []


def _ref_list(asset: Any) -> list[str]:
    refs: list[str] = []
    for u in _as_list(getattr(asset, "ref_images", None)):
        refs.append(u)
    v = getattr(asset, "views", None) or {}
    for k in ("front", "side", "back"):
        if v.get(k):
            refs.append(str(v[k]))
    for e in (v.get("expression") or []):
        if isinstance(e, dict):
            refs.append(str(e.get("url") or ""))
        elif isinstance(e, str):
            refs.append(e)
    return sorted(x for x in refs if x)


def fingerprint(asset: Any) -> str:
    """生成 32 位一致性指纹（sha256 前缀）。"""
    refs = _ref_list(asset)
    seed = (getattr(asset, "seed", None) or "").strip()
    base = "|".join(refs)
    if seed:
        base += f"#seed={seed}"
    base += f"#name={(getattr(asset, 'name', '') or '').strip().lower()}"
    base += f"#desc={(getattr(asset, 'description', '') or '').strip().lower()}"
    import hashlib
    return hashlib.sha256(base.encode()).hexdigest()[:32]


def _jaccard(a: list[str], b: list[str]) -> float:
    if not a and not b:
        return 0.0
    sa, sb = set(a), set(b)
    return len(sa & sb) / len(sa | sb)


def _embedding(asset: Any) -> list[float] | None:
    cons = getattr(asset, "consistency", None) or {}
    if not isinstance(cons, dict):
        return None
    v = cons.get("embedding")
    if isinstance(v, list) and len(v) >= 8:
        return [float(x) for x in v]
    return None


def _cosine(a: list[float], b: list[float]) -> float:
    import math
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return round(dot / (na * nb), 4)


def _grade(score: float) -> tuple[str, str]:
    if score >= 0.85:
        return "same", "一致（同角色/同场景）"
    if score >= 0.60:
        return "likely", "大概率一致，建议复核"
    if score >= 0.35:
        return "review", "需人工确认"
    return "different", "不一致"


def compare(a: Any, b: Any) -> dict[str, Any]:
    refs_a, refs_b = _ref_list(a), _ref_list(b)
    seed_a, seed_b = (getattr(a, "seed", None) or "").strip(), (getattr(b, "seed", None) or "").strip()
    fp_a, fp_b = fingerprint(a), fingerprint(b)

    name_same = bool(getattr(a, "name", "")) and \
        (a.name or "").strip().lower() == (b.name or "").strip().lower()
    desc_same = bool(getattr(a, "description", "")) and \
        (a.description or "").strip().lower() == (b.description or "").strip().lower()
    seed_match = bool(seed_a) and seed_a == seed_b
    fp_match = fp_a == fp_b

    # 启发式分（向量精排时作为佐证）
    score = 0.0
    reasons: list[str] = []
    if seed_match:
        score += 0.30
        reasons.append("一致性种子相同")
    if fp_match:
        score += 0.55
        reasons.append("参考图指纹一致")
    else:
        jac = _jaccard(refs_a, refs_b)
        score += jac * 0.25
        if jac > 0:
            reasons.append(f"参考图交集 {jac:.0%}")
    if name_same:
        score += 0.10
        reasons.append("名称相同")
    if desc_same:
        score += 0.05
        reasons.append("描述一致")
    score = round(min(1.0, score), 2)

    # 真人脸 / 特征向量精排：双方都有向量时，以余弦相似度为主判据
    emb_a, emb_b = _embedding(a), _embedding(b)
    embedding_sim: float | None = None
    if emb_a and emb_b:
        embedding_sim = _cosine(emb_a, emb_b)
        similarity = embedding_sim
        match_method = "embedding"
        reasons.append(f"特征向量余弦相似度 {embedding_sim:.0%}")
        grade, grade_text = _grade(similarity)
    else:
        similarity = score
        match_method = "heuristic"
        grade, grade_text = _grade(score)

    return {
        "asset_a": {"id": a.id, "name": a.name, "drama_id": a.drama_id,
                    "seed": a.seed, "fingerprint": fp_a},
        "asset_b": {"id": b.id, "name": b.name, "drama_id": b.drama_id,
                    "seed": b.seed, "fingerprint": fp_b},
        "seed_match": seed_match,
        "fingerprint_match": fp_match,
        "match_method": match_method,
        "embedding_similarity": embedding_sim,
        "heuristic_score": score,
        "similarity": similarity,
        "grade": grade,
        "grade_text": grade_text,
        "reasons": reasons,
    }
