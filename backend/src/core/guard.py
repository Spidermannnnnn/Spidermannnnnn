from __future__ import annotations
from dataclasses import dataclass
from fastapi import HTTPException
from .sensitive_filter import load_sensitive_words
import re

@dataclass
class Hit:
    field: str
    word: str
    level: str = "major"

class ComplianceError(HTTPException):
    def __init__(self, hits):
        super().__init__(status_code=409, detail={
            "code": "CONTENT_BLOCKED", "msg": "内容未通过合规校验，已拒绝入库",
            "hits": [h.__dict__ for h in hits][:20]})

_WORD_CACHE = None
async def _words():
    global _WORD_CACHE
    if _WORD_CACHE is None:
        _WORD_CACHE = [w.strip() for w in (await load_sensitive_words() or []) if w.strip()]
    return _WORD_CACHE

async def invalidate_words():
    global _WORD_CACHE
    _WORD_CACHE = None

def _norm(s: str) -> str:
    s = s.translate(str.maketrans(
        "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ",
        "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
    return re.sub(r"[\s·•\-\_\.\*]+", "", s)

async def assert_text_clean(obj, *, fields=("title","lines","prompt","dialogue","name"), scene="write"):
    words = await _words()
    if not words:
        return
    hits = []
    low = {w: _norm(w) for w in words}
    def walk(node, path):
        if isinstance(node, str):
            n = _norm(node)
            for w, nw in low.items():
                if nw and nw in n:
                    hits.append(Hit(field=path or "<root>", word=w))
        elif isinstance(node, dict):
            for k, v in node.items():
                if k in fields or not k:
                    walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
    walk(obj, "")
    if hits:
        try:
            from .audit import log_audit
            await log_audit(action="compliance.text_block", scene=scene, hits=len(hits))
        except Exception:
            pass
        raise ComplianceError(hits)

async def mask_text(obj, *, fields=("title","lines","prompt","dialogue","name")):
    from .sensitive_filter import replace_sensitive
    if isinstance(obj, str):
        return await replace_sensitive(obj)
    if isinstance(obj, dict):
        return {k: (await mask_text(v, fields=fields) if k in fields else v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [await mask_text(v, fields=fields) for v in obj]
    return obj


