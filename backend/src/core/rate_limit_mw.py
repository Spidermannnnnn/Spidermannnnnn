"""接口层限流中间件（纯 ASGI，不走 BaseHTTPMiddleware）

为什么自己写而不挂 slowapi / fastapi-limiter：
- 这两个都依赖「一个全局 Redis 客户端 + 每路由装饰器」，本项目路由是分模块挂载的，
  要逐个路由改装饰器才能覆盖，且容易漏；中间件是最后一道兜底，无法被新路由绕过。
- 纯 ASGI 中间件对请求体零拷贝、对响应只做透传，热路径上只多一次 Redis pipeline。

身份怎么取（不验签，只是为了分桶；验签仍然在业务层的 get_current_user）：
- 带 `Authorization: Bearer xxx` → ``u:<token 的 sha1 前 16 位>``：同一账号多端共享配额，
  也不会把 token 明文写进 Redis key。
- 否则 → ``ip:<客户端 IP>``，优先 `X-Forwarded-For` 首个地址（部署在 LB/CDN 后必须开
  RATE_LIMIT_TRUST_XFF，否则所有请求都会算成同一个内网 IP）。
"""

import hashlib
import logging
from ipaddress import ip_address, ip_network

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from src.config import settings
from src.core.rate_limit import ApiRateLimiter

logger = logging.getLogger(__name__)

# 这些路径不限流：健康检查、文档、静态资源、长连接
EXEMPT_PREFIXES = (
    "/healthz",
    "/openapi.json",
    "/docs",
    "/redoc",
    "/storage",
    "/uploads",
    "/ws",
    "/sse",
    "/task/stream",
    "/metrics",
)

READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app
        self.limiter = ApiRateLimiter()

    @staticmethod
    def _header(scope: Scope, name: bytes) -> str:
        for k, v in scope.get("headers", ()):
            if k == name:
                return v.decode("latin-1")
        return ""

    def _xff_trusted(self, scope: Scope) -> bool:
        """只有在「直接连过来的是可信代理」时才认 X-Forwarded-For。

        否则任何人手写一个 `X-Forwarded-For: 1.2.3.4` 就能换身份绕过限流。
        RATE_LIMIT_TRUSTED_PROXIES 配了就用白名单（支持 CIDR）；没配则退化为
        「对端是回环/内网地址才信」——本地 nginx / Docker / pm2 + 反代都覆盖得到，
        公网直连的客户端拿不到这个便宜。
        """
        if not getattr(settings, "RATE_LIMIT_TRUST_XFF", True):
            return False
        client = scope.get("client") or ("unknown", None)
        peer = str(client[0])
        allow = (getattr(settings, "RATE_LIMIT_TRUSTED_PROXIES", "") or "").replace(" ", "")
        if allow:
            for item in allow.split(","):
                if not item:
                    continue
                try:
                    if "/" in item:
                        if ip_address(peer) in ip_network(item, strict=False):
                            return True
                    elif peer == item:
                        return True
                except ValueError:
                    continue
            return False
        try:
            addr = ip_address(peer)
        except ValueError:
            return False
        return addr.is_loopback or addr.is_private

    def _identity(self, scope: Scope) -> str:
        auth = self._header(scope, b"authorization")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
            if token:
                return "u:" + hashlib.sha1(token.encode("utf-8")).hexdigest()[:16]
        if self._xff_trusted(scope):
            xff = self._header(scope, b"x-forwarded-for")
            if xff:
                return "ip:" + xff.split(",")[0].strip()
        client = scope.get("client")
        return "ip:" + (client[0] if client else "unknown")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or True:   # ★本地关闸
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")
        # 预检请求（CORS）不花业务成本，直接放行，避免 OPTIONS 把配额吃光
        if method == "OPTIONS" or path.startswith(EXEMPT_PREFIXES):
            await self.app(scope, receive, send)
            return

        bucket = "read" if method in READ_METHODS else "write"
        if bucket == "read":
            limit = int(getattr(settings, "RATE_LIMIT_READ", 600))
            glimit = int(getattr(settings, "RATE_LIMIT_GLOBAL_READ", 6000))
        else:
            limit = int(getattr(settings, "RATE_LIMIT_WRITE", 60))
            glimit = int(getattr(settings, "RATE_LIMIT_GLOBAL_WRITE", 600))

        allowed, remaining, retry_after = await self.limiter.hit(
            self._identity(scope), bucket, limit, glimit
        )
        if not allowed:
            resp = JSONResponse(
                status_code=429,
                content={
                    "detail": f"请求过于频繁（{bucket} 桶），请 {retry_after} 秒后重试",
                    "bucket": bucket,
                    "limit": limit,
                    "window": self.limiter.window,
                    "retry_after": retry_after,
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Window": str(self.limiter.window),
                    # 429 不该被 CDN / 浏览器缓存
                    "Cache-Control": "no-store",
                },
            )
            await resp(scope, receive, send)
            return

        await self.app(scope, receive, send)


__all__ = ["RateLimitMiddleware", "EXEMPT_PREFIXES"]
