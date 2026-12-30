"""
播放地址签发回归。

跑法（CWD=backend，服务需已启动；改端口用 --base）：
  & ..\\.venv\\Scripts\\python.exe scripts\\test_play_url.py --base http://127.0.0.1:8100

覆盖：
1. 外链剧目 → mode=external，地址原样返回
2. 对象存储剧目 → mode=presigned（或 cdn），且签发出来的地址能真的拉到字节流（Range 请求 206）
3. 不存在的剧目 → 404
4. 播放地址带 ETag，且条件请求 304（说明可以放心让客户端缓存）
5. 测完把 DB 里的测试地址还原（不会污染剧目数据）
"""
import argparse
import asyncio
import sys
from pathlib import Path

# 允许直接用 `python scripts\xxx.py` 跑（sys.path[0] 是 scripts\）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncpg
import httpx

DSN = dict(host="127.0.0.1", port=5434, user="postgres", password="root", database="dh_saas")
ok_all = True


def check(name, cond, detail=""):
    global ok_all
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not cond:
        ok_all = False


async def pick_object() -> str | None:
    """从 MinIO 里找一个真实存在的 mp4，构造本站存储地址。"""
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    from src.config import settings
    from src.core.storage import _minio_client, _minio_reachable

    if not _minio_reachable():
        return None
    c = _minio_client()
    for o in c.list_objects(settings.MINIO_BUCKET_ASSETS, recursive=True):
        if o.object_name.endswith(".mp4"):
            return f"/storage/{settings.MINIO_BUCKET_ASSETS}/{o.object_name}"
    return None


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    ap.add_argument("--drama-id", type=int, default=2, help="用来做对象存储测试的剧目 id（测完会还原）")
    args = ap.parse_args()

    # 0) CDN 模式纯函数校验（不需要服务，直接改内存配置试签）
    from src.config import settings
    from src.core.play_url import sign_play_url

    saved = (settings.CDN_ENABLED, settings.CDN_BASE_URL, settings.CDN_AUTH_KEY)
    try:
        settings.CDN_ENABLED = True
        settings.CDN_BASE_URL = "https://cdn.example.com"
        settings.CDN_AUTH_KEY = "secret-key"
        got = sign_play_url("/storage/drama-assets/watermark/test.mp4", 600)
        check("CDN 模式 mode=cdn", got["mode"] == "cdn", f"url={str(got['url'])[:90]}")
        check("CDN 域名与路径正确", got["url"].startswith("https://cdn.example.com/drama-assets/watermark/test.mp4"),
              str(got["url"])[:110])
        # 复算 auth_key，确认签名算法自洽（阿里云 A 型：md5("<path>-<ts>-<rand>-0-<key>")）
        if "auth_key=" in (got.get("url") or ""):
            import hashlib

            q = got["url"].split("auth_key=", 1)[1]
            ts, rand, uid, digest = q.split("-")
            calc = hashlib.md5(f"/drama-assets/watermark/test.mp4-{ts}-{rand}-{uid}-secret-key".encode()).hexdigest()
            check("CDN auth_key 签名可复算", calc == digest, f"{digest[:12]} vs {calc[:12]}")
    finally:
        settings.CDN_ENABLED, settings.CDN_BASE_URL, settings.CDN_AUTH_KEY = saved

    obj_url = await pick_object()
    if not obj_url:
        print("[warn] MinIO 里没有 mp4 对象，跳过 presigned 用例")

    conn = await asyncpg.connect(**DSN)
    old = await conn.fetchval("select final_video_url from drama where id=$1", args.drama_id)
    if old is None:
        print(f"[warn] 剧目 {args.drama_id} 不存在，跳过")
        await conn.close()
        sys.exit(1)

    c = httpx.Client(base_url=args.base, timeout=25)
    token = c.post("/api/v1/auth/login", data={"username": "admin", "password": "Admin@2026"}).json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}

    try:
        # 1) 不存在
        r = c.get("/api/v1/drama/999999/play-url", headers=H)
        check("不存在的剧目返回 404", r.status_code == 404, f"status={r.status_code}")

        # 2) 外链（用剧目 1，原本就是三方地址）
        r1 = c.get("/api/v1/drama/1/play-url", headers=H)
        body1 = r1.json() if r1.status_code == 200 else {}
        check("外链剧目返回 200", r1.status_code == 200, str(body1)[:80])
        check("外链 mode=external", body1.get("mode") == "external", f"mode={body1.get('mode')}")

        # 3) 对象存储地址
        if obj_url:
            await conn.execute("update drama set final_video_url=$1 where id=$2", obj_url, args.drama_id)
            r2 = c.get(f"/api/v1/drama/{args.drama_id}/play-url", headers=H)
            body2 = r2.json() if r2.status_code == 200 else {}
            check("对象存储剧目返回 200", r2.status_code == 200, str(body2)[:100])
            check("mode 为 cdn/presigned", body2.get("mode") in ("cdn", "presigned"), f"mode={body2.get('mode')}")
            check("返回签名有效期", isinstance(body2.get("expires_in"), int) and body2["expires_in"] > 0,
                  f"expires_in={body2.get('expires_in')}")

            signed_url = body2.get("url") or ""
            if signed_url:
                rr = httpx.get(signed_url, headers={"Range": "bytes=0-1023"}, timeout=25)
                check("签发地址能拉到字节流", rr.status_code in (200, 206),
                      f"status={rr.status_code} bytes={len(rr.content)} type={rr.headers.get('content-type')}")
                check("返回的是视频类型", "video" in (rr.headers.get("content-type") or ""),
                      rr.headers.get("content-type") or "")

        # 4) ETag
        etag = r1.headers.get("etag")
        check("播放地址带 ETag", bool(etag), f"ETag={etag}")
        if etag:
            r304 = c.get("/api/v1/drama/1/play-url", headers={"If-None-Match": etag, **H})
            check("条件请求 304", r304.status_code == 304, f"status={r304.status_code} body={len(r304.content)}B")
    finally:
        # 无论断言成败都还原，避免测试把剧目指向测试对象
        await conn.execute("update drama set final_video_url=$1 where id=$2", old, args.drama_id)
        await conn.close()
        print(f"[cleanup] 剧目 {args.drama_id} 地址已还原")

    print("\n全部通过" if ok_all else "\n存在失败项")
    sys.exit(0 if ok_all else 2)


asyncio.run(main())
