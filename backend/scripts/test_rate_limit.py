"""接口层限流回归（RateLimitMiddleware / ApiRateLimiter）

覆盖：
1. 单身份读桶打满 → 429，且带 Retry-After / X-RateLimit-* / Cache-Control: no-store
2. 换一个身份（不同 X-Forwarded-For）同一窗口内仍然 200 —— 证明是按身份分桶，不是全局误伤
3. 写桶同样生效（POST 打满后 429），且 422 这种业务拒绝也照常扣配额
4. 白名单路径（/healthz、/openapi.json）不限流
5. Redis 里的计数键符合 ``rl:<bucket>:<identity>:<window>`` 结构，且带 TTL（不会永久残留）

注意：第 1/3 步会真的把某个伪造身份的配额打满，所以全程用**编造的 X-Forwarded-For**，
不会影响真实客户端（127.0.0.1 的实际配额仍然干净）。

用法（CWD=backend，服务需带 RATE_LIMIT_ENABLED=true 运行）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_rate_limit.py --base http://127.0.0.1:8100
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.rate_limit_mw import RateLimitMiddleware  # noqa: E402

FAILS: list[str] = []
READ_IP = "203.0.113.11"     # 专门用来把读桶打满的伪造客户端
OTHER_IP = "203.0.113.12"    # 隔离验证用
WRITE_IP = "203.0.113.13"


def check(name: str, cond: bool, extra: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name}   {extra}")
        FAILS.append(name)


async def hammer(c: httpx.AsyncClient, ip: str, method: str, path: str, times: int, **kw) -> list[httpx.Response]:
    """串行打 n 发（限流判定要顺序，不然前几发并发会一起挤进窗口导致数字不稳）。"""
    out = []
    for _ in range(times):
        out.append(await c.request(method, path, headers={"X-Forwarded-For": ip}, **kw))
    return out


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    ap.add_argument("--read-limit", type=int, default=600, help="与服务端 RATE_LIMIT_READ 一致")
    ap.add_argument("--write-limit", type=int, default=60, help="与服务端 RATE_LIMIT_WRITE 一致")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    async with httpx.AsyncClient(base_url=base, timeout=20) as c:
        print("== 0. 前置：确认服务活着 ==")
        h = await c.get("/healthz")
        check("healthz 200", h.status_code == 200, str(h.status_code))

        print(f"== 1. 读桶：{args.read_limit} 后应 429 ==")
        t0 = time.perf_counter()
        res = await hammer(c, READ_IP, "GET", "/api/v1/drama/list", args.read_limit + 5)
        ok_cnt = sum(1 for r in res if r.status_code == 200)
        limited = [r for r in res if r.status_code == 429]
        print(f"     200={ok_cnt}  429={len(limited)}  用时 {time.perf_counter() - t0:.1f}s")
        check("命中 429", bool(limited), f"200={ok_cnt}")
        check("放行数量不超过阈值", ok_cnt <= args.read_limit, f"ok={ok_cnt} limit={args.read_limit}")
        if limited:
            r429 = limited[0]
            check("429 带 Retry-After", r429.headers.get("Retry-After", "").isdigit(), r429.headers.get("Retry-After", ""))
            check("Retry-After 在窗口内", 1 <= int(r429.headers.get("Retry-After", "0")) <= 61, r429.headers.get("Retry-After", ""))
            check("429 带 X-RateLimit-Limit", r429.headers.get("X-RateLimit-Limit", "") == str(args.read_limit),
                  r429.headers.get("X-RateLimit-Limit", ""))
            check("429 带 X-RateLimit-Remaining=0", r429.headers.get("X-RateLimit-Remaining") == "0")
            check("429 不可缓存", r429.headers.get("Cache-Control") == "no-store", r429.headers.get("Cache-Control", ""))
            body = r429.json()
            check("429 body 有 bucket/detail", body.get("bucket") == "read" and "频繁" in body.get("detail", ""), str(body)[:160])

        print("== 2. 换身份不被误伤 ==")
        other = await hammer(c, OTHER_IP, "GET", "/api/v1/drama/list", 3)
        check("另一 IP 仍 200", all(r.status_code == 200 for r in other),
              ", ".join(str(r.status_code) for r in other))

        print(f"== 3. 写桶：{args.write_limit} 后应 429 ==")
        # 用「必被业务拒绝、但仍是写请求」的打点：未登录 POST /api/v1/recharge → 401
        # 注意 401/422 都算「被放行到业务层」，只有 429 才是限流拦住，所以按「非 429」计数
        w = await hammer(c, WRITE_IP, "POST", "/api/v1/recharge", args.write_limit + 5, json={})
        w_ok = sum(1 for r in w if r.status_code != 429)
        w_429 = [r for r in w if r.status_code == 429]
        print(f"     放行(非429)={w_ok}  首个状态={w[0].status_code}  429={len(w_429)}")
        check("写请求先到业务层（401/422）", w[0].status_code != 429, str(w[0].status_code))
        check("写桶命中 429", bool(w_429), f"codes={[r.status_code for r in w[:3]]}")
        check("写桶放行数量不超过阈值", w_ok <= args.write_limit, f"ok={w_ok} limit={args.write_limit}")
        if w_429:
            check("写桶 429 bucket=write", w_429[0].json().get("bucket") == "write", str(w_429[0].json())[:160])

        print("== 4. 白名单不限流 ==")
        hz = await hammer(c, READ_IP, "GET", "/healthz", 40)
        check("healthz 全 200（即使该 IP 读桶已满）", all(r.status_code == 200 for r in hz),
              ", ".join(str(r.status_code) for r in hz))
        spec = await c.get("/openapi.json", headers={"X-Forwarded-For": READ_IP})
        check("openapi.json 200", spec.status_code == 200, str(spec.status_code))
        opt = await c.request("OPTIONS", "/api/v1/drama/list", headers={"X-Forwarded-For": READ_IP})
        check("OPTIONS 预检放行（非 429）", opt.status_code != 429, str(opt.status_code))

        print("== 5. Redis 计数键结构 / TTL ==")
        try:
            from src.core.redis_client import get_redis

            rc = get_redis()
            keys = await rc.keys("rl:*")
            sample = sorted(keys)[:5]
            print(f"     键数量 {len(keys)}，样例 {sample}")
            check("键结构正确", all(k.startswith("rl:") for k in keys) and len(keys) > 0, str(sample))
            ttl = await rc.ttl(keys[0]) if keys else -2
            check("计数键有 TTL（不残留）", 0 < ttl <= 70, f"ttl={ttl}")
            # 清理本次测试伪造身份留下的计数，避免影响同一窗口内的后续测试
            for ip in (READ_IP, OTHER_IP, WRITE_IP):
                for bucket in ("read", "write"):
                    for k in await rc.keys(f"rl:{bucket}:ip:{ip}:*"):
                        await rc.delete(k)
            print("     已清理测试身份计数")
        except Exception as e:  # noqa: BLE001
            check("读取 Redis 计数键", False, f"{type(e).__name__}: {e}")

    # 6. XFF 伪造防护（纯本地判定，不发请求）
    print("== 6. 公网对端伪造 XFF 不换身份 ==")

    def _ident(peer: str, xff: str) -> str:
        mw = RateLimitMiddleware.__new__(RateLimitMiddleware)
        scope = {
            "type": "http",
            "client": (peer, 1234),
            "headers": [(b"x-forwarded-for", xff.encode())] if xff else [],
        }
        return RateLimitMiddleware._identity(mw, scope)

    check("公网对端 + 伪造 XFF → 仍按真实对端分桶",
          _ident("8.8.8.8", "1.2.3.4") == "ip:8.8.8.8",
          _ident("8.8.8.8", "1.2.3.4"))
    check("内网对端（反代）+ XFF → 按 XFF 分桶",
          _ident("127.0.0.1", "1.2.3.4") == "ip:1.2.3.4",
          _ident("127.0.0.1", "1.2.3.4"))
    check("XFF 只取第一跳", _ident("10.0.0.2", "1.2.3.4, 5.6.7.8") == "ip:1.2.3.4",
          _ident("10.0.0.2", "1.2.3.4, 5.6.7.8"))

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
