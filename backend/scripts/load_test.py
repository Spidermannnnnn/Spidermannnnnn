"""
轻量压测脚本：测热点读接口的 QPS 与延迟分位。

用法（CWD 必须是 backend）：
  # 单接口，固定并发，跑 15 秒
  & ..\\.venv\\Scripts\\python.exe scripts\\load_test.py --path /api/v1/drama/list --concurrency 50 --duration 15

  # 一次跑多接口对比
  ... --path /api/v1/drama/list --path /api/v1/drama/1 --concurrency 100 --duration 20

  # 多进程客户端（本机压本机时必须用，否则测的是压测机的上限）
  ... --concurrency 50 --processes 4

  # 输出 JSON 便于存档对比
  ... --json out.json

为什么一定要 --processes：
服务端和压测客户端跑在同一台机器、同一个 Python 进程模型下时，GIL 与单核 CPU 会先把
「客户端」打成瓶颈。实测同样 50 并发，服务端 1 个 worker 和 4 个 worker 的 QPS 完全一样
（67 左右），纯 /healthz（无鉴权无 DB）也是这样——说明瓶颈不在服务端。
用 4 个压测进程才能把客户端开销摊到多核上，测出服务端的真实上限。

判定口径：
- 单进程 + 本机：只能看「相对变化」（优化前后同条件对比），绝对值不可信；
- 多进程客户端：绝对值可用，但仍受本机 CPU 总核数限制。
"""
import argparse
import asyncio
import json
import statistics
import sys
import time

import httpx

DEFAULT_BASE = "http://127.0.0.1:8000"



async def login(client: httpx.AsyncClient, base: str, username: str, password: str) -> str:
    """登录拿 token。登录接口只收 form-data（OAuth2PasswordRequestForm）。"""
    r = await client.post(
        f"{base}/api/v1/auth/login",
        data={"username": username, "password": password},
        timeout=20,
    )
    r.raise_for_status()
    data = r.json()
    token = data.get("access_token") or data.get("data", {}).get("access_token")
    if not token:
        raise SystemExit(f"登录响应里没有 access_token：{str(data)[:200]}")
    return token


class Stats:
    def __init__(self):
        self.lat: list[float] = []
        self.ok = 0
        self.err = 0
        self.err_samples: dict[str, int] = {}

    def add(self, seconds: float, ok: bool, err_text: str = ""):
        self.lat.append(seconds)
        if ok:
            self.ok += 1
        else:
            self.err += 1
            if err_text:
                k = err_text[:80]
                self.err_samples[k] = self.err_samples.get(k, 0) + 1

    def pct(self, p: float) -> float:
        if not self.lat:
            return 0.0
        s = sorted(self.lat)
        idx = min(len(s) - 1, max(0, int(round(p / 100.0 * (len(s) - 1)))))
        return s[idx]


async def worker(client: httpx.AsyncClient, url: str, deadline: float, stats: Stats, xff: str = ""):
    while True:
        left = deadline - time.perf_counter()
        if left <= 0:
            return
        t0 = time.perf_counter()
        try:
            r = await client.get(url, timeout=min(30.0, max(1.0, left)),
                                 headers={"X-Forwarded-For": xff} if xff else None)
            ok = 200 <= r.status_code < 300
            stats.add(time.perf_counter() - t0, ok, "" if ok else f"HTTP {r.status_code}")
        except Exception as e:  # noqa: BLE001
            stats.add(time.perf_counter() - t0, False, f"{type(e).__name__}: {e}")


async def run_one(base: str, path: str, concurrency: int, duration: int, token: str,
                  xff_random: bool = False) -> dict:
    """顺序回归时刷新 token 没必要，token 有效期足够覆盖一轮压测。

    xff_random：每个 worker 用不同的伪造 X-Forwarded-For，模拟「很多真实客户端」。
    接口层限流是按身份分桶的，单 IP 打满 600 次/分钟就会被 429，
    这时压出来的 QPS 是限流阈值而不是服务端上限。
    """
    import random

    url = base + path
    limits = httpx.Limits(max_connections=concurrency + 20, max_keepalive_connections=concurrency + 20)
    # 限流身份优先按 Authorization 分桶，所以「模拟多客户端」时必须切匿名，
    # 否则 100 个 worker 共用一个 token = 一个身份 = 600 次/分钟就被 429 截断。
    # 公开读接口（剧目列表/详情、healthz）切匿名不影响结果。
    client_headers = {} if xff_random else {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(
        headers=client_headers,
        limits=limits,
        timeout=30,
    ) as client:
        # 预热：先打 20 发，避免把 TCP 建连成本算进 QPS
        warm = asyncio.gather(*[client.get(url) for _ in range(min(20, concurrency))], return_exceptions=True)
        await warm

        stats = Stats()
        deadline = time.perf_counter() + duration
        t_start = time.perf_counter()
        xffs = [f"10.{random.randint(0, 254)}.{random.randint(0, 254)}.{random.randint(1, 254)}"
                for _ in range(concurrency)] if xff_random else [""] * concurrency
        await asyncio.gather(*[
            worker(client, url, deadline, stats, xffs[i]) for i in range(concurrency)
        ])
        elapsed = time.perf_counter() - t_start

    total = stats.ok + stats.err
    qps = stats.ok / elapsed if elapsed > 0 else 0
    return {
        "path": path,
        "concurrency": concurrency,
        "duration_sec": round(elapsed, 2),
        "total": total,
        "ok": stats.ok,
        "err": stats.err,
        "error_rate": round(stats.err / total * 100, 2) if total else 0.0,
        "qps": round(qps, 1),
        "p50_ms": round(stats.pct(50) * 1000, 1),
        "p95_ms": round(stats.pct(95) * 1000, 1),
        "p99_ms": round(stats.pct(99) * 1000, 1),
        "avg_ms": round(statistics.fmean(stats.lat) * 1000, 1) if stats.lat else 0,
        "max_ms": round(max(stats.lat) * 1000, 1) if stats.lat else 0,
        "err_samples": stats.err_samples,
        # 抽样延迟，供多进程合并后重算分位（不发全量，避免进程间传输过大）
        "lat_sample": stats.lat[:: max(1, len(stats.lat) // 2000)] if stats.lat else [],
    }


def _proc_entry(kw: dict) -> dict:
    """子进程入口：自己登录、自己压、返回自己的统计。用于 --processes N。"""

    async def _inner():
        async with httpx.AsyncClient(timeout=30) as c:
            token = await login(c, kw["base"], kw["user"], kw["password"])
        # 每进程分担一部分并发
        return await run_one(kw["base"], kw["path"], kw["concurrency"], kw["duration"], token,
                             xff_random=kw.get("xff_random", False))

    return asyncio.run(_inner())


def merge_results(rows: list[dict], path: str) -> dict:
    """把同一接口的多个进程结果合并：QPS 相加、延迟按抽样合并重算分位。"""
    total = sum(r["total"] for r in rows)
    ok = sum(r["ok"] for r in rows)
    err = sum(r["err"] for r in rows)
    qps = sum(r["qps"] for r in rows)
    lat = []
    for r in rows:
        lat.extend(r.get("lat_sample") or [])

    def pct(p: float) -> float:
        if not lat:
            return 0.0
        s = sorted(lat)
        i = min(len(s) - 1, max(0, int(round(p / 100.0 * (len(s) - 1)))))
        return round(s[i] * 1000, 1)

    return {
        "path": path,
        "concurrency": sum(r["concurrency"] for r in rows),
        "processes": len(rows),
        "duration_sec": max(r["duration_sec"] for r in rows),
        "total": total,
        "ok": ok,
        "err": err,
        "error_rate": round(err / total * 100, 2) if total else 0.0,
        "qps": round(qps, 1),
        "p50_ms": pct(50),
        "p95_ms": pct(95),
        "p99_ms": pct(99),
        "avg_ms": round(statistics.fmean(lat) * 1000, 1) if lat else 0,
        "max_ms": round(max(lat) * 1000, 1) if lat else 0,
        "err_samples": {k: sum(r["err_samples"].get(k, 0) for r in rows) for k in (rows[0]["err_samples"] if rows else {})},
    }


def print_table(rows: list[dict]):
    head = ["接口", "并发", "QPS", "P50", "P95", "P99", "错误率"]
    widths = [34, 6, 9, 9, 9, 9, 8]
    line = lambda vals: "  ".join(str(v).ljust(w) for v, w in zip(vals, widths))  # noqa: E731
    print(line(head))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print(line([
            r["path"], r["concurrency"], r["qps"],
            f'{r["p50_ms"]}ms', f'{r["p95_ms"]}ms', f'{r["p99_ms"]}ms',
            f'{r["error_rate"]}%',
        ]))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--path", action="append", default=[])
    ap.add_argument("--concurrency", type=int, default=50, help="总并发（多进程时平均分配）")
    ap.add_argument("--duration", type=int, default=15)
    ap.add_argument("--processes", type=int, default=1, help=">1 时用多进程客户端，本机压本机必开")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", default="Admin@2026")
    ap.add_argument("--json", default="")
    ap.add_argument("--xff-random", action="store_true",
                    help="每个 worker 用不同 X-Forwarded-For，模拟多客户端，避免被接口层限流打成 429")
    args = ap.parse_args()

    paths = args.path or ["/api/v1/drama/list"]
    procs = max(1, args.processes)
    print(f"目标 {args.base}  并发 {args.concurrency}  进程 {procs}  每接口 {args.duration}s"
          + ("  多客户端XFF" if args.xff_random else "") + "\n")

    rows = []
    for p in paths:
        if procs == 1:
            async with httpx.AsyncClient(timeout=30) as c:
                token = await login(c, args.base, args.user, args.password)
            r = await run_one(args.base, p, args.concurrency, args.duration, token,
                              xff_random=args.xff_random)
        else:
            from concurrent.futures import ProcessPoolExecutor

            # 每进程分到的并发尽量均分，余数补给前几个进程
            base_cc, rest = divmod(args.concurrency, procs)
            jobs = []
            for i in range(procs):
                cc = base_cc + (1 if i < rest else 0)
                if cc <= 0:
                    continue
                jobs.append({
                    "base": args.base, "path": p, "concurrency": cc,
                    "duration": args.duration, "user": args.user, "password": args.password,
                    "xff_random": args.xff_random,
                })
            with ProcessPoolExecutor(max_workers=len(jobs)) as ex:
                parts = list(ex.map(_proc_entry, jobs))
            r = merge_results(parts, p)
        rows.append(r)
        print(f'  {p}: QPS={r["qps"]} P95={r["p95_ms"]}ms 错误率={r["error_rate"]}%')

    print()
    print_table(rows)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        print(f"\n已写出 {args.json}")

    if any(r["err"] for r in rows):
        sys.exit(2)


if __name__ == "__main__":
    asyncio.run(main())
