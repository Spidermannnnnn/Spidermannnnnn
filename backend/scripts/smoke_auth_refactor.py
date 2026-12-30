"""鉴权改造冒烟：把所有无路径参数的 GET 接口打一遍，看有没有 5xx。

用途：把 get_current_user 的返回类型从 ORM User 改成 CachedUser 之后，
确认没有接口还在依赖 ORM 实例的隐式行为（懒加载、session 绑定、属性缺失）。

跑法（服务需已启动）：
  & ..\\.venv\\Scripts\\python.exe scripts\smoke_auth_refactor.py --base http://127.0.0.1:8100
"""
import argparse
import re
import sys

import httpx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    c = httpx.Client(base_url=args.base, timeout=20)
    token = c.post("/api/v1/auth/login", data={"username": "admin", "password": "Admin@2026"}).json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}

    spec = c.get("/openapi.json").json()
    targets = []
    for path, ops in spec["paths"].items():
        get = ops.get("get")
        if not get:
            continue
        # 只打不需要路径参数的（避免造数据依赖）
        if "{" in path:
            continue
        # 跳过 webhook/回调类
        if re.search(r"callback|notify|webhook", path):
            continue
        targets.append(path)

    if args.limit:
        targets = targets[: args.limit]

    bad = []
    for p in targets:
        try:
            r = c.get(p, headers=H)
        except Exception as e:  # noqa: BLE001
            bad.append((p, "EXC", f"{type(e).__name__}"))
            continue
        if r.status_code >= 500:
            body = r.text[:120].replace("\n", " ")
            bad.append((p, r.status_code, body))

    print(f"共请求 {len(targets)} 个 GET 接口")
    if bad:
        print("以下接口 5xx / 异常：")
        for p, s, b in bad:
            print(f"  {s}  {p}  {b}")
        sys.exit(2)
    print("全部无 5xx")


if __name__ == "__main__":
    main()
