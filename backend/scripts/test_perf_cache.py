"""
性能改造回归：缓存命中、缓存失效、鉴权兼容、ETag/304。

跑法（CWD=backend，服务需已在运行）：
  & ..\\.venv\\Scripts\\python.exe scripts\\test_perf_cache.py            # 默认 8000
  & ..\\.venv\\Scripts\\python.exe scripts\\test_perf_cache.py --base http://127.0.0.1:8100

断言项：
1. 连续两次 /drama/list 结果一致，且第二次明显更快（命中缓存）
2. Redis 里存在 c:drama:* 键
3. 修改剧目标题后，列表立即反映新值（写后 bump 生效，不是等 TTL）
4. /drama/{id} 返回 owned 字段（鉴权 + 用户维度数据没被公共缓存污染）
5. 鉴权仍有效：无 token 401，有 token 200
6. GET 返回 ETag，带 If-None-Match 时返回 304 空体
"""
import argparse
import sys
import time
from pathlib import Path

# 允许直接用 `python scripts\xxx.py` 跑：sys.path[0] 是 scripts\ 而非 backend\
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
    token = r.json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}

    # 5-a 无 token：列表/详情已对游客开放（否则 CDN 无法缓存带鉴权的响应）
    r = c.get("/api/v1/drama/list")
    check("无 token 也可读列表（公开）", r.status_code == 200, f"status={r.status_code}")
    cc_anon = (r.headers.get("cache-control") or "").lower()
    check("列表给的是 public + s-maxage（CDN 可缓存）",
          "public" in cc_anon and "s-maxage" in cc_anon, f"CC={cc_anon}")
    r_st = c.get("/api/v1/drama/1/state")
    check("用户态接口无 token 返回 401", r_st.status_code == 401, f"status={r_st.status_code}")

    # 让第一次请求确定走冷路径：bump 一下版本号，否则上一轮或批量压测留下的
    # 热缓存会让「冷 vs 热」对比失真（两个都 3ms 谁也看不出差别）。
    try:
        import asyncio as _aio

        from src.core.cache import bump_namespace

        _aio.run(bump_namespace("drama"))
    except Exception as e:  # noqa: BLE001
        print(f"[warn] bump 失败，冷热对比可能不准：{e}")

    # 1 缓存命中：连续请求
    t0 = time.perf_counter()
    r1 = c.get("/api/v1/drama/list", headers=H)
    t_cold = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    r2 = c.get("/api/v1/drama/list", headers=H)
    t_hot = (time.perf_counter() - t0) * 1000
    check("列表两次状态码一致", r1.status_code == 200 == r2.status_code)
    check("列表两次内容一致", r1.json() == r2.json())
    check("第二次更快（命中缓存）", t_hot <= t_cold, f"cold={t_cold:.1f}ms hot={t_hot:.1f}ms")

    # 2 Redis 键存在
    try:
        import redis

        from src.config import settings

        rc = redis.from_url(settings.REDIS_URL, decode_responses=True)
        keys = rc.keys("c:drama:*")
        vkeys = rc.keys("c:v:drama")
        check("Redis 存在列表缓存键", len(keys) >= 1, f"{len(keys)} 个数据键, 版本键 {vkeys}")
        check("Redis 存在用户缓存键", len(rc.keys("u:*")) >= 1, f"{len(rc.keys('u:*'))} 个")
    except Exception as e:  # noqa: BLE001
        check("Redis 检查", False, str(e))

    # 4 详情：公开投影不含成片地址，用户态单独走 /state
    items = r1.json()["list"]
    if items:
        did = items[0]["id"]
        rd = c.get(f"/api/v1/drama/{did}", headers=H)
        body = rd.json() if rd.status_code == 200 else {}
        check("详情返回 200", rd.status_code == 200, f"status={rd.status_code}")
        check("公开详情不含成片地址（防白送直链）",
              "final_video_url" not in body and "video_url" not in body,
              f"keys={sorted(body.keys())}")
        check("公开详情不含 owned（用户态已拆分）", "owned" not in body)
        rs = c.get(f"/api/v1/drama/{did}/state", headers=H)
        check("用户态接口返回 owned", rs.status_code == 200 and rs.json().get("owned") is not None,
              f"owned={rs.json().get('owned') if rs.status_code == 200 else rs.status_code}")
        check("用户态接口 private 缓存（不进 CDN）",
              "private" in (rs.headers.get("cache-control") or "").lower(),
              f"CC={rs.headers.get('cache-control')}")
        rpa = c.get(f"/api/v1/drama/{did}/play-url", headers=H)
        check("解锁用户可取到播放地址", rpa.status_code == 200 and bool(rpa.json().get("url")),
              f"mode={rpa.json().get('mode') if rpa.status_code == 200 else rpa.status_code}")

        # 3 写后失效（先清掉可能被上一轮测试加上去的后缀，避免标题被反复污染）
        old_title = items[0]["title"].replace("-缓存测试", "")
        new_title = old_title + "-缓存测试"
        ru = c.put(f"/api/v1/drama-admin/{did}", headers=H, json={"title": new_title})
        check("改标题成功", ru.status_code == 200, f"status={ru.status_code}")
        rl = c.get("/api/v1/drama/list", headers=H)
        titles = [x["title"] for x in rl.json()["list"]]
        check("列表立即反映新标题（bump 生效）", new_title in titles, str(titles[:3]))

        # 还原
        c.put(f"/api/v1/drama-admin/{did}", headers=H, json={"title": old_title})
        rl2 = c.get("/api/v1/drama/list", headers=H)
        check("还原后标题恢复", old_title in [x["title"] for x in rl2.json()["list"]])
    else:
        check("列表为空（跳过失效测试）", True)

    # 5-b 有 token
    r = c.get("/api/v1/drama/list", headers=H)
    check("有 token 返回 200", r.status_code == 200)

    # 6 ETag / 304
    etag = r.headers.get("etag")
    check("列表响应带 ETag", bool(etag), f"ETag={etag}")
    check("列表带 Cache-Control", "max-age" in (r.headers.get("cache-control") or ""),
          f"CC={r.headers.get('cache-control')}")
    if etag:
        r304 = c.get("/api/v1/drama/list", headers={"If-None-Match": etag, **H})
        check("If-None-Match 返回 304 且空体", r304.status_code == 304 and len(r304.content) == 0,
              f"status={r304.status_code} body={len(r304.content)}B")

    print("\n全部通过" if ok_all else "\n存在失败项")
    sys.exit(0 if ok_all else 2)


if __name__ == "__main__":
    main()
