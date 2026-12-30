# src/core/scope.py —— 令牌是唯一真相。
# 传了别人的 -> 403 甩脸上，绝不"悄悄改查自己"（那是假闸，测试会误判成还漏）
from fastapi import HTTPException
import logging

log = logging.getLogger("scope")


def _as_int(v, default=0):
    """admin.tenant_id 库里可能是 NULL/''，一律落成 int，别让 None != 0 把自己关门外。"""
    if v is None or v == "":
        return default
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def scope_ids(user, tenant_id, user_id, where="resource"):
    me_u = getattr(user, "id", None)
    me_t = _as_int(getattr(user, "tenant_id", None), 0)
    if me_u is None:
        raise HTTPException(401, "bad token principal")
    me_u = int(me_u)

    # ★ 关键：只要传了、且传的不是我自己 -> 当场 403，不回落
    bad_u = user_id is not None and _as_int(user_id, -1) != me_u
    bad_t = tenant_id is not None and _as_int(tenant_id, -1) != me_t
    if bad_u or bad_t:
        log.warning("SCOPE_DENY uid=%s me_t=%s want_u=%s want_t=%s where=%s",
                    me_u, me_t, user_id, tenant_id, where)
        raise HTTPException(403, "forbidden: cannot access another principal's %s" % where)
    return me_t, me_u


def scope_ids_audit(user, tenant_id, user_id, where="audit"):
    """audit.py 专用：超管可查，但必须留痕。"""
    me_u = getattr(user, "id", None)
    me_t = _as_int(getattr(user, "tenant_id", None), 0)
    if me_u is None:
        raise HTTPException(401, "bad token principal")
    me_u = int(me_u)
    is_root = bool(getattr(user, "is_superuser", False))
    bad_u = user_id is not None and _as_int(user_id, -1) != me_u
    bad_t = tenant_id is not None and _as_int(tenant_id, -1) != me_t
    if (bad_u or bad_t) and not is_root:
        log.warning("AUDIT_DENY uid=%s want_u=%s want_t=%s", me_u, user_id, tenant_id)
        raise HTTPException(403, "forbidden: cannot read another principal's %s" % where)
    if is_root and (bad_u or bad_t):
        log.warning("AUDIT_ROOT_IMPERSONATE admin=%s -> u=%s t=%s where=%s",
                    me_u, user_id, tenant_id, where)
    return (_as_int(tenant_id, me_t) if is_root else me_t,
            _as_int(user_id, me_u)   if is_root else me_u)