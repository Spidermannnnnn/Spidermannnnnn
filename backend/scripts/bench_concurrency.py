"""并发压测：给出这套本机栈「能扛多少并发 / 多少 QPS」的真实数字。

不是估算：真的发请求、真的排队，记录 p50/p90/p99 与错误率。
压的是只读接口，不加 need 写库压力；每个并发档跑 N 个请求。

用法（CWD=backend）：
  ..\\.venv\\Scripts\\python.exe scripts\\bench_concurrency.py
  ..\\.venv\\Scripts\\python.exe scripts\\bench_concurrency.py --conc 10,30,60 --total 600
"""
from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PATHS = [
    "/api/v1/production/providers",   # 纯配置读取，最轻
    "/api/v1/billing/info",           # 3 次查库 + 序列化
    "/api/v1/dashboard/overview",     # 多表聚合，最重
]


async def one(client: httpx.AsyncClient, path: str, headers: dict) -> tuple[int, float]:
    t0 = time.perf_counter()
    try:
        r = await client.get(path, headers=headers)
        return r.status_code, (time.perf_counter() - t0) * 1000
    except Exception:
        return 0, (time.perf_counter() - t0) * 1000


async def run_level(base: str, headers: dict, conc: int, total: int) -> dict:
    per_path = max(1, total // conc)
    lat: list[float] = []
    codes: dict[int, int] = {}
    t0 = time.perf_counter()
    async with httpx.AsyncClient(base_url=base, timeout=30,
                                 limits=httpx.Limits(max_connections=conc + 5)) as c:
        async def worker(path: str):
            for _ in range(per_path):
                code, ms = await one(c, path, headers)
                lat.append(ms)
                codes[code] = codes.get(code, 0) + 1

        await asyncio.gather(*[worker(PATHS[i % len(PATHS)]) for i in range(conc)])
    wall = time.perf_counter() - t0
    lat.sort()
    p = lambda q: lat[min(len(lat) - 1, int(len(lat) * q))]  # noqa: E731
    ok = sum(v for k, v in codes.items() if k == 200)
    return {"conc": conc, "n": len(lat), "wall": round(wall, 2),
            "qps": round(len(lat) / wall, 1) if wall else 0,
            "p50": round(p(0.5), 1), "p90": round(p(0.9), 1), "p99": round(p(0.99), 1),
            "max": round(lat[-1], 1), "ok_rate": round(ok / len(lat) * 100, 1),
            "codes": codes}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    ap.add_argument("--conc", default="5,10,20,40,80")
    ap.add_argument("--total", type=int, default=200, help="每档总请求数")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    with httpx.Client(base_url=base, timeout=20) as c:
        r = c.post("/api/v1/auth/login", data={"username": "admin", "password": "Admin@2026"})
        if r.status_code != 200:
            print("登录失败", r.status_code)
            return 2
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    print(f"目标 {base}  每档 {args.total} 请求  混合 {len(PATHS)} 个只读接口")
    rows = []
    for conc in [int(x) for x in args.conc.split(",") if x.strip()]:
        row = asyncio.run(run_level(base, headers, conc, args.total))
        rows.append(row)
        print(f"  并发 {row['conc']:>3} | QPS {row['qps']:>6} | p50 {row['p50']:>6}ms "
              f"p90 {row['p90']:>6}ms p99 {row['p99']:>6}ms | 成功 {row['ok_rate']}% | 耗时 {row['wall']}s")

    best = max(rows, key=lambda r: r["qps"])
    print(f"\nQPS 峰值出现在并发 {best['conc']}：{best['qps']} req/s（p99 {best['p99']}ms）")
    bad = [r for r in rows if r["ok_rate"] < 99]
    if bad:
        print("开始失真/出错的档位：", [(r["conc"], r["ok_rate"], r["codes"]) for r in bad])
    print("注：单机 + 1 个 uvicorn 主进程（8100）+ 2 worker（8101），Postgres 100 连接上限；"
          "数字只代表这套本机配置。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
