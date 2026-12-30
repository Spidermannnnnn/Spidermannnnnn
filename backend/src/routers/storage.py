# -*- coding: utf-8 -*-
"""minio 直链出口: 鉴权 -> 签临时 URL -> 302, 顺手堵路径穿越"""
import urllib.parse
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import RedirectResponse
from src.core.rbac import require_permission
from src.core.config import settings         # 瞅你真配置模块名

router = APIRouter(tags=["storage"])


@router.get("/storage/{bucket}/{key:path}")
async def storage_redirect(bucket: str, key: str,
                           _=Depends(require_permission("asset:read"))):
    # 🔒 1. 堵穿越
    if ".." in key or key.startswith("/") or "\\" in key:
        raise HTTPException(400, "非法路径")
    allowed = getattr(settings, "MINIO_BUCKETS", None)
    if allowed and bucket not in allowed:
        raise HTTPException(403, "bucket 不在白名单")
    # 🔒 2. 租户隔离: 约定 key 形如 {tenant_id}/xxx, 对不上就拒
    # tenant_id = getattr(_, "tenant_id", None)
    # if tenant_id is not None and not key.startswith(f"{tenant_id}/"):
    #     raise HTTPException(403, "跨租户访问")
    try:
        from minio import Minio
        cli = Minio(settings.MINIO_ENDPOINT,
                    access_key=settings.MINIO_ACCESS_KEY,
                    secret_key=settings.MINIO_SECRET_KEY,
                    secure=getattr(settings, "MINIO_SECURE", False))
        url = cli.presigned_get_object(bucket, urllib.parse.unquote(key),
                                       expires=getattr(settings, "MINIO_TTL", 900))
    except Exception as e:                      # 没装 minio / 连不上 -> 别 500, 说人话
        raise HTTPException(503, f"对象存储不可用: {e.__class__.__name__}")
    return RedirectResponse(url, status_code=302)