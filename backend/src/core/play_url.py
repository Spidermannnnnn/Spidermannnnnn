"""
播放地址签发：把「库里存的成片 URL」变成「客户端可以直接拉的地址」。

为什么必须做这件事：
成片放在对象存储里，前端直接拿到 `/storage/<bucket>/<key>` 意味着**每一次分片请求
都要经过 FastAPI 反代**。一个用户看 10 分钟视频会产生几十上百个 range 请求，
1 亿 DAU 时这一层会先把应用打挂，而应用在这一层什么业务也没做。

正确做法是：应用只负责「签发地址」，字节流走 CDN/对象存储，永不经过应用。

三种落地形态（按配置自动选择）：

1. `CDN_ENABLED=true` + `CDN_BASE_URL`：返回 `<CDN>/<bucket>/<key>`，可选带
   阿里云 A 型 URL 鉴权（`auth_key=ts-rand-0-md5(path-ts-rand-0-key)`），
   CDN 回源到对象存储。这是生产形态。
2. 未配 CDN：返回 MinIO 预签名直链（有效期默认 4 小时），客户端直连对象存储。
   这是本地/内网形态，同样不经过应用。
3. 外链（http 三方地址）或 `/uploads/` 本地文件：原样返回，不做签名。

⚠️ 预签名 URL 的 host 是 `MINIO_ENDPOINT`。如果对象存储只在内网可达、对外是 CDN 域名，
   必须走形态 1；形态 2 只适合客户端与对象存储网络可达的场景。
"""
from __future__ import annotations

import hashlib
import time
import uuid
from datetime import timedelta
from urllib.parse import urlparse

from src.config import settings
from src.core.storage import _minio_client, _minio_reachable, parse_object_ref


def _cdn_url(bucket: str, key: str, expire_seconds: int) -> str:
    base = settings.CDN_BASE_URL.rstrip("/")
    path = f"/{bucket}/{key}"
    if not settings.CDN_AUTH_KEY:
        # 不带鉴权：依赖 CDN 侧的 referer/UA/IP 防盗链，最简形态
        return base + path

    # 阿里云 CDN A 型鉴权：md5("<path>-<timestamp>-<rand>-0-<key>")
    ts = int(time.time()) + expire_seconds
    rand = uuid.uuid4().hex[:8]
    digest = hashlib.md5(f"{path}-{ts}-{rand}-0-{settings.CDN_AUTH_KEY}".encode()).hexdigest()
    return f"{base}{path}?auth_key={ts}-{rand}-0-{digest}"


def _presigned(bucket: str, key: str, expire_seconds: int) -> str | None:
    if not _minio_reachable(timeout=2.0):
        return None
    try:
        client = _minio_client()
        return client.presigned_get_object(bucket, key, expires=timedelta(seconds=expire_seconds))
    except Exception as e:  # noqa: BLE001 —— 签发失败不应 500，由调用方回退
        print(f"[play_url] 预签名失败 {bucket}/{key}: {e}")
        return None


def sign_play_url(raw_url: str | None, expire_seconds: int | None = None) -> dict:
    """把成片地址签成可播放地址。

    返回：
      {
        "url": "https://...",        # 客户端直接用的地址
        "mode": "cdn" | "presigned" | "external" | "local" | "fallback" | "none",
        "expires_in": 14400,          # 秒；-1 表示长期有效（外链/本地）
      }
    """
    expire = int(expire_seconds or settings.PLAY_URL_EXPIRE)

    if not raw_url:
        return {"url": None, "mode": "none", "expires_in": 0}

    raw = raw_url.strip()

    # 1) 本站对象存储引用 → CDN 或预签名
    ref = parse_object_ref(raw)
    if ref:
        bucket, key = ref
        if settings.CDN_ENABLED and settings.CDN_BASE_URL:
            return {"url": _cdn_url(bucket, key, expire), "mode": "cdn", "expires_in": expire}
        signed = _presigned(bucket, key, expire)
        if signed:
            return {"url": signed, "mode": "presigned", "expires_in": expire}
        # 对象存储不可达：退回库里存的原地址（前端可能仍能通过 /storage 反代看到）
        return {"url": raw, "mode": "fallback", "expires_in": -1}

    # 2) 本地 uploads
    if raw.startswith("/uploads/") or raw.startswith("uploads/"):
        return {"url": raw, "mode": "local", "expires_in": -1}

    # 3) 外链
    try:
        u = urlparse(raw)
    except ValueError:
        return {"url": raw, "mode": "fallback", "expires_in": -1}
    if u.scheme in ("http", "https") and u.netloc:
        return {"url": raw, "mode": "external", "expires_in": -1}

    return {"url": raw, "mode": "fallback", "expires_in": -1}
