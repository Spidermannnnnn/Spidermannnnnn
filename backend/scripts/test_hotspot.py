"""单剧目热点降级回归（src/core/hotspot.py + /drama/{id} 降级路径）

覆盖：
1. 同一部剧 60s 内读次数打够 HOTSPOT_DRAMA_QPM 之后，响应头出现 X-Hotspot: 1
2. 热点期间详情快照的 TTL 被拉长到 HOTSPOT_CACHE_TTL（DB 回源频率下降一个数量级）
3. 降级不影响正确性：热点前后返回的 payload 一致（不是返回空壳）
4. 热点计数键 ``hot:drama:<id>:<window>`` 存在且带 TTL（不会永久残留）
5. 延迟不退化：热点阶段的 P50 不高于冷阶段（因为都是 Redis 命中，没回源 DB）

用法（CWD=backend，服务在 8100 跑）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_hotspot.py --base http://127.0.0.1:8100
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name}   {extra}")
        FAILS.append(name)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    ap.add_argument("--drama-id", type=int, default=1)
    ap.add_argument("--total", type=int, default=700)
    ap.add_argument("--concurrency", type=int, default=20)
    args = ap.parse_args()

    from src.config import settings
    from src.core.redis_client import get_redis

    qpm = int(getattr(settings, "HOTSPOT_DRAMA_QPM", 500))
    hot_ttl = int(getattr(settings, "HOTSPOT_CACHE_TTL", 600))
    url = f"{args.base}/api/v1/drama/{args.drama_id}"
    rc = get_redis()

    async with httpx.AsyncClient(timeout=15) as c:
        print("== 0. 前置：清掉本次测试的热点计数与详情缓存 ==")
        hot_keys = await rc.keys(f"hot:drama:{args.drama_id}:*")
        for k in hot_keys:
            await rc.delete(k)
        ver = await rc.get("c:v:drama") or "0"
        cache_key = f"c:drama:{ver}:detail:{args.drama_id}"
        await rc.delete(cache_key)
        r = await c.get(url, headers={"X-Forwarded-For": "198.51.100.201"})
        check("服务活着 / 冷缓存可回源", r.status_code == 200, f"{r.status_code}")
        cold = r.json()
        print(f"     TTL={await rc.ttl(cache_key)}s（冷态应为 READ_CACHE_TTL)")

        print(f"== 1. 打 {args.total} 次（阈值 {qpm}/min，并发 {args.concurrency}）==")
        lat_cold: list[float] = []
        lat_hot: list[float] = []
        seen_hot = 0
        bad = 0
        lock = asyncio.Lock()
        counters = {"n": 0}

        async def one(i: int):
            hdr = {"X-Forwarded-For": f"198.51.100.{10 + (i % 200)}"}
            t0 = time.perf_counter()
            r = await c.get(url, headers=hdr)
            dt = (time.perf_counter() - t0) * 1000
            async with lock:
                counters["n"] += 1
                idx = counters["n"]
            if r.status_code != 200:
                async with lock:
                    nonlocal bad
                    bad += 1
                return
            is_hot = r.headers.get("X-Hotspot") == "1"
            async with lock:
                nonlocal seen_hot
                if is_hot:
                    seen_hot += 1
                (lat_hot if is_hot else lat_cold).append(dt)

        sem = asyncio.Semaphore(args.concurrency)

        async def wrapped(i: int):
            async with sem:
                await one(i)

        t_start = time.perf_counter()
        await asyncio.gather(*(wrapped(i) for i in range(args.total)))
        dur = time.perf_counter() - t_start
        print(f"     用时 {dur:.1f}s  成功 {args.total - bad}  非200 {bad}  X-Hotspot=1 次数 {seen_hot}")

        check("热点被识别（出现 X-Hotspot: 1）", seen_hot > 0, f"seen={seen_hot}")
        if seen_hot:
            check("热点从阈值之后才开始生效", seen_hot <= args.total - qpm + args.concurrency,
                  f"seen={seen_hot} total={args.total} qpm={qpm}")
        check("没有因为热点降级而报错", bad == 0, f"非200={bad}")

        print("== 2. 热点期间快照 TTL 已拉长 ==")
        ttl = await rc.ttl(cache_key)
        print(f"     当前 TTL={ttl}s（期望 ≈ {hot_ttl}s）")
        check("TTL 拉到 HOTSPOT_CACHE_TTL 量级", ttl > settings.READ_CACHE_TTL * 5, f"ttl={ttl}")

        print("== 3. 降级不改变内容 ==")
        r2 = await c.get(url, headers={"X-Forwarded-For": "198.51.100.222"})
        check("热点态仍 200", r2.status_code == 200, f"{r2.status_code}")
        same = json.dumps(r2.json(), sort_keys=True, ensure_ascii=False) == json.dumps(
            cold, sort_keys=True, ensure_ascii=False
        )
        check("payload 与冷态一致（不是空壳）", same, "diff")
        check("热点态响应带 X-Hotspot", r2.headers.get("X-Hotspot") == "1", r2.headers.get("X-Hotspot"))

        print("== 4. 计数键结构 / TTL ==")
        hk = await rc.keys(f"hot:drama:{args.drama_id}:*")
        print(f"     键 {hk} 值 {[await rc.get(k) for k in hk]}")
        check("热点计数键存在且计数 ≥ 阈值", bool(hk) and int(await rc.get(hk[0]) or 0) >= qpm,
              str([await rc.get(k) for k in hk]))
        check("计数键带 TTL（不残留）", bool(hk) and await rc.ttl(hk[0]) > 0, str(hk))

        print("== 5. 延迟没有退化 ==")
        if lat_cold and lat_hot:
            p_cold = statistics.median(lat_cold)
            p_hot = statistics.median(lat_hot)
            print(f"     冷态 P50={p_cold:.1f}ms（n={len(lat_cold)}）  热点态 P50={p_hot:.1f}ms（n={len(lat_hot)}）")
            check("热点态 P50 不超过冷态 1.5 倍", p_hot <= p_cold * 1.5, f"{p_hot:.1f} vs {p_cold:.1f}")
        else:
            check("采样足够对比延迟", False, f"cold={len(lat_cold)} hot={len(lat_hot)}")

        print("== 6. 清理 ==")
        for k in await rc.keys(f"hot:drama:{args.drama_id}:*"):
            await rc.delete(k)
        await rc.expire(cache_key, settings.READ_CACHE_TTL)
        print(f"     已删热点计数并把快照 TTL 恢复到 {settings.READ_CACHE_TTL}s")

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
