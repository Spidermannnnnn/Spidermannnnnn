"""CDN 防盗链签名（/api/v1/cdn/sign）。

注意：这是一个**待接入真实 CDN** 的签名实现，域名 ``*.drama-saas-cdn.com`` 与 md5 签名算法
都是占位（不同厂商鉴权算法不同：阿里云 md5(path+expire+key)、腾讯云 md5(key+path+expire)），
接入前必须替换成厂商算法，并把 CDN_SECRET 配成真实密钥。

相对原实现修了三处：
1. 原来**完全匿名**——任何人都能给自己签任意路径的播放地址，等于没有防盗链；现在要求
   登录 + ``cdn:sign`` 权限（管理员角色带 ``*`` 通配，普通用户默认没有）。
2. ``expire_sec`` 原来无上限，可以签出 10 年有效的地址；现在钳到 60 ~ 86400 秒。
3. path 做基础校验，禁止 ``..`` 穿越与非站内路径。
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException

from src.config import settings
from src.core.rbac import require_permission

logger = logging.getLogger(__name__)

router = APIRouter(tags=["CDN 签名"])

CDN_SECRET = getattr(settings, "CDN_SECRET", "") or "drama-cdn-secret-2026"
CDN_HOST_SUFFIX = getattr(settings, "CDN_HOST_SUFFIX", "") or "drama-saas-cdn.com"
MAX_EXPIRE = 86400


@router.get("/cdn/sign")
async def sign_cdn_url(
    path: str,
    tenant_id: int = 1,
    expire_sec: int = 3600,
    _=Depends(require_permission("cdn:sign")),
):
    if not path.startswith("/") or ".." in path or "://" in path:
        raise HTTPException(400, "path 必须是站内绝对路径且不能包含 ..")
    if not (60 <= expire_sec <= MAX_EXPIRE):
        raise HTTPException(400, f"expire_sec 必须在 60 ~ {MAX_EXPIRE} 秒之间")
    if CDN_SECRET == "drama-cdn-secret-2026":
        logger.warning("CDN_SECRET 仍是默认值，签名可被伪造，上线前必须换成真实密钥")

    expire = int((datetime.now() + timedelta(seconds=expire_sec)).timestamp())
    sign = hashlib.md5(f"{path}{expire}{CDN_SECRET}".encode()).hexdigest()
    return {
        "signed_url": f"https://{tenant_id}.{CDN_HOST_SUFFIX}{path}?expire={expire}&sign={sign}",
        "expire": expire,
    }
