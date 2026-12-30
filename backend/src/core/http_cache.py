"""
HTTP 层缓存：ETag + 304。

为什么加这一层：Redis 缓存解决的是「同一份内容不重复查库」，但每次请求仍要把完整 JSON
序列化、走网络传给客户端。内容型 GET 接口加上 ETag 后，客户端第二轮开始只发一个
`If-None-Match`，服务端返回 304 空体——带宽和序列化成本都省掉。

对 5 万 QPS 的读接口，这通常能省掉 30%~50% 的出口带宽。

注意：
- 这里的响应是「已登录用户可见的公开内容」，所以 `Cache-Control` 用 private，
  表示允许浏览器/App 本地缓存，但不要被共享代理按 URL 缓存（因为鉴权头不同）。
- 若以后列表对游客开放（真正 public），把 private 换成 public 并加 s-maxage，CDN 才能吃到。 ← 已经这么做了，见 routers/drama.py 的 list/detail
"""
import hashlib
import json

from fastapi import Request, Response


def etag_json(
    payload,
    request: Request,
    max_age: int = 30,
    swr: int = 60,
    private: bool = True,
    s_maxage: int | None = None,
) -> Response:
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    etag = '"%s"' % hashlib.md5(body).hexdigest()

    # private：只允许浏览器/App 本地缓存（响应里含用户态数据时用）
    # public + s-maxage：允许 CDN 边缘缓存（响应与用户无关时用，这是 1 亿 DAU 的关键）
    if private:
        cache_control = f"private, max-age={max_age}, stale-while-revalidate={swr}"
    else:
        sm = s_maxage if s_maxage is not None else max_age
        cache_control = f"public, max-age={max_age}, s-maxage={sm}, stale-while-revalidate={swr}"

    inm = request.headers.get("if-none-match") or ""
    if inm and etag in [t.strip() for t in inm.split(",")]:
        return Response(
            status_code=304,
            headers={"ETag": etag, "Cache-Control": cache_control},
        )

    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"ETag": etag, "Cache-Control": cache_control},
    )
