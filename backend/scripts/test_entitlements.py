"""
用户态成本压降回归：entitlements 全量包 + play-url 结果缓存。

跑法（CWD=backend，服务需在运行）：
  & ..\\.venv\\Scripts\\python.exe scripts\\test_entitlements.py --base http://127.0.0.1:8100

要解决的问题：
  详情页 QPS 5 万时，`/state` 和 `/play-url` 两条不可缓存的接口会跟着起量。
  本脚本验证把它们压下去的两个手段是否真的生效：
  1. `/pay/entitlements` 一次拿到全部解锁剧目，端侧缓存后单集判断不再请求服务端
  2. `/play-url` 的签发结果按 (用户, 剧目, 地址, CDN 配置) 缓存，重复播放零查库
"""
import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

ok_all = True


def check(name: str, cond: bool, detail: str = ""):
    global ok_all
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not cond:
        ok_all = False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    args = ap.parse_args()

    c = httpx.Client(base_url=args.base, timeout=20)
    r = c.post("/api/v1/auth/login", data={"username": "admin", "password": "Admin@2026"})
    if r.status_code != 200:
        print("登录失败：", r.status_code, r.text[:200])
        sys.exit(1)
    H = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # ---------- 1. entitlements 基本契约 ----------
    r_anon = c.get("/api/v1/pay/entitlements")
    check("entitlements 匿名 401", r_anon.status_code == 401, f"status={r_anon.status_code}")

    r1 = c.get("/api/v1/pay/entitlements", headers=H)
    check("entitlements 登录后 200", r1.status_code == 200, f"status={r1.status_code}")
    body = r1.json() if r1.status_code == 200 else {}
    check("返回 owned_drama_ids 列表", isinstance(body.get("owned_drama_ids"), list),
          str(body.get("owned_drama_ids")))
    check("返回 free_drama_ids（免费剧自动解锁）", isinstance(body.get("free_drama_ids"), list),
          str(body.get("free_drama_ids")))
    cc = (r1.headers.get("cache-control") or "").lower()
    check("entitlements 是 private（不进 CDN）", "private" in cc, f"CC={cc}")
    check("entitlements 端侧可缓存 300s（减少启动请求）", "max-age=300" in cc, f"CC={cc}")

    # ---------- 2. 幂等 + ETag ----------
    r2 = c.get("/api/v1/pay/entitlements", headers=H)
    check("两次结果一致", r1.content == r2.content, f"len={len(r1.content)}/{len(r2.content)}")
    etag = r1.headers.get("etag")
    check("带 ETag", bool(etag), f"ETag={etag}")
    if etag:
        r304 = c.get("/api/v1/pay/entitlements", headers={"If-None-Match": etag, **H})
        check("条件请求 304 空体", r304.status_code == 304 and len(r304.content) == 0,
              f"status={r304.status_code} body={len(r304.content)}B")

    # ---------- 3. Redis 里有缓存键 ----------
    try:
        import redis

        from src.config import settings

        rc = redis.from_url(settings.REDIS_URL, decode_responses=True)
        ent_keys = [k for k in rc.keys("c:owned:*") if ":ent:" in k]
        check("entitlements 进了 Redis", len(ent_keys) >= 1, f"{len(ent_keys)} 个键")
    except Exception as e:  # noqa: BLE001
        check("Redis 检查", False, str(e))

    # ---------- 4. play-url 结果缓存 ----------
    item = (body.get("owned_drama_ids") or [None])[0]
    if not item:
        check("有可测剧目", False, "owned 为空")
        sys.exit(2)

    t0 = time.perf_counter()
    p1 = c.get(f"/api/v1/drama/{item}/play-url", headers=H)
    t_first = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    p2 = c.get(f"/api/v1/drama/{item}/play-url", headers=H)
    t_second = (time.perf_counter() - t0) * 1000

    check("play-url 200", p1.status_code == 200, f"status={p1.status_code}")
    u1 = p1.json().get("url") if p1.status_code == 200 else None
    u2 = p2.json().get("url") if p2.status_code == 200 else None
    check("两次签发返回同一地址（命中缓存）", u1 == u2 and bool(u1),
          f"first={t_first:.1f}ms second={t_second:.1f}ms")
    check("第二次不慢于第一次", t_second <= t_first + 5,
          f"first={t_first:.1f}ms second={t_second:.1f}ms")

    try:
        import redis

        from src.config import settings

        rc = redis.from_url(settings.REDIS_URL, decode_responses=True)
        pu_keys = rc.keys("c:playurl:*")
        check("签名结果进了 Redis（重复播放零查库）", len(pu_keys) >= 1, f"{len(pu_keys)} 个键")
        if pu_keys:
            ttl = rc.ttl(pu_keys[0])
            check("签名缓存 TTL 短于地址有效期（不会返回已过期地址）",
                  0 < ttl <= settings.PLAY_URL_EXPIRE,
                  f"ttl={ttl}s expire={settings.PLAY_URL_EXPIRE}s")
    except Exception as e:  # noqa: BLE001
        check("签名缓存检查", False, str(e))

    # ---------- 5. 购买后立即失效 ----------
    # 不真扣钱：只验证「bump 之后缓存被重算」这条链路
    try:
        from src.core.cache import bump_namespace

        asyncio.run(bump_namespace("owned"))
        r3 = c.get("/api/v1/pay/entitlements", headers=H)
        check("bump 后 entitlements 仍可用（可重算）", r3.status_code == 200)
        check("bump 后 ETag 不变（内容未变，客户端不会白刷）",
              r3.headers.get("etag") == etag, f"{etag} vs {r3.headers.get('etag')}")
        # 清掉本脚本产生的 play-url 缓存，避免下次跑时第一次也命中缓存
        asyncio.run(bump_namespace("playurl"))
    except Exception as e:  # noqa: BLE001
        check("bump 验证", False, str(e))

    print("\n全部通过" if ok_all else "\n存在失败项")
    sys.exit(0 if ok_all else 2)


if __name__ == "__main__":
    main()
