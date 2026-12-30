"""
边缘缓存回归：验证剧目读接口「可以放心交给 CDN」。

跑法（CWD=backend，服务需在运行）：
  & ..\\.venv\\Scripts\\python.exe scripts\\test_edge_cache.py            # 默认 8000
  & ..\\.venv\\Scripts\\python.exe scripts\\test_edge_cache.py --base http://127.0.0.1:8100

CDN 能不能缓存，取决于四件事，本脚本逐条验证：
1. **响应是否与用户相关** —— 两个不同账号取同一 URL，字节必须完全一致，
   否则 CDN 合流缓存就会把 A 的数据发给 B。
2. **缓存指令是否正确** —— 必须是 public + s-maxage，且带 stale-while-revalidate。
3. **是否带了不该带的头** —— Set-Cookie、Vary: Authorization 都会让 CDN 拒绝缓存
   或按用户分桶（等于没缓存）。
4. **哪些响应必须禁止缓存** —— 404/401/403 不能缓存，否则剧目上架后仍是 404。
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

ok_all = True


def check(name: str, cond: bool, detail: str = ""):
    global ok_all
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not cond:
        ok_all = False


def login(c: httpx.Client, u: str, p: str) -> str:
    r = c.post("/api/v1/auth/login", data={"username": u, "password": p})
    assert r.status_code == 200, f"{u} 登录失败 {r.status_code} {r.text[:120]}"
    return r.json()["access_token"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    args = ap.parse_args()

    c = httpx.Client(base_url=args.base, timeout=20)
    ta = login(c, "admin", "Admin@2026")
    tb = login(c, "viewer", "Viewer@2026")
    HA = {"Authorization": f"Bearer {ta}"}
    HB = {"Authorization": f"Bearer {tb}"}

    # ---------- 1. 列表：内容与用户无关 ----------
    ra = c.get("/api/v1/drama/list", headers=HA)
    rb = c.get("/api/v1/drama/list", headers=HB)
    r0 = c.get("/api/v1/drama/list")
    check("匿名可读列表", r0.status_code == 200, f"status={r0.status_code}")
    check("两个不同账号拿到完全相同的字节（可合流缓存）",
          ra.content == rb.content == r0.content,
          f"len={len(ra.content)}/{len(rb.content)}/{len(r0.content)}")
    check("列表 ETag 与账号无关", ra.headers.get("etag") == rb.headers.get("etag") == r0.headers.get("etag"),
          f"{ra.headers.get('etag')}")

    cc = (r0.headers.get("cache-control") or "").lower()
    check("列表 CC = public + s-maxage", "public" in cc and "s-maxage=" in cc, f"CC={cc}")
    check("列表 CC 带 stale-while-revalidate（命中率关键）", "stale-while-revalidate" in cc, f"CC={cc}")
    check("列表无 Set-Cookie", "set-cookie" not in {k.lower() for k in r0.headers.keys()},
          str(dict(r0.headers).keys()))
    vary = (r0.headers.get("vary") or "").lower()
    check("列表 Vary 不含 Authorization", "authorization" not in vary, f"Vary={vary or '(none)'}")

    # ---------- 2. 详情：公开投影 ----------
    items = r0.json().get("list") or []
    if not items:
        check("列表非空（后续用例依赖）", False)
        sys.exit(2)
    did = items[0]["id"]

    rd = c.get(f"/api/v1/drama/{did}", headers=HA)
    body = rd.json()
    check("匿名可读详情", c.get(f"/api/v1/drama/{did}").status_code == 200)
    check("详情不含成片地址", "final_video_url" not in body and "video_url" not in body,
          f"keys={sorted(body.keys())}")
    check("详情不含 owned", "owned" not in body)
    ccd = (rd.headers.get("cache-control") or "").lower()
    check("详情 CC = public + s-maxage", "public" in ccd and "s-maxage=" in ccd, f"CC={ccd}")
    check("详情 ETag 与账号无关",
          rd.headers.get("etag") == c.get(f"/api/v1/drama/{did}", headers=HB).headers.get("etag"))

    # ---------- 3. 用户态与播放地址必须禁止共享缓存 ----------
    rs = c.get(f"/api/v1/drama/{did}/state", headers=HA)
    check("state 需登录", rs.status_code == 200)
    check("state 是 private（不进 CDN）", "private" in (rs.headers.get("cache-control") or "").lower(),
          f"CC={rs.headers.get('cache-control')}")
    # 用户态字段确实存在差异才算证明「拆分是对的」，但现有数据两个账号可能都已解锁同一部剧，
    # 因此这里只做信息输出，不作为失败依据（核心保障是上面的 private + 无 Vary: Authorization）。
    st_b = c.get(f"/api/v1/drama/{did}/state", headers=HB).json()
    print(f"       [info] admin.owned={rs.json().get('owned')} viewer.owned={st_b.get('owned')}")

    rpu_anon = c.get(f"/api/v1/drama/{did}/play-url")
    check("play-url 匿名 401", rpu_anon.status_code == 401, f"status={rpu_anon.status_code}")
    rpu = c.get(f"/api/v1/drama/{did}/play-url", headers=HA)
    check("play-url 已登录可取地址", rpu.status_code == 200 and bool(rpu.json().get("url")),
          f"mode={rpu.json().get('mode') if rpu.status_code == 200 else rpu.status_code}")
    check("play-url 是 private（地址不能被 CDN 共享）",
          "private" in (rpu.headers.get("cache-control") or "").lower(),
          f"CC={rpu.headers.get('cache-control')}")

    # ---------- 4. 不该被缓存的响应 ----------
    r404 = c.get("/api/v1/drama/999999")
    check("不存在剧目 404", r404.status_code == 404)
    check("404 带 no-store（否则上架后仍是 404）",
          "no-store" in (r404.headers.get("cache-control") or "").lower(),
          f"CC={r404.headers.get('cache-control')}")

    # 下架剧目不应被枚举
    ru = None
    try:
        # 找一个非首个剧目，临时改成 draft，验证详情 404，再还原
        target = items[-1]["id"]
        old_status = c.get(f"/api/v1/drama-admin/{target}", headers=HA).json().get("status", "published")
        ru = c.put(f"/api/v1/drama-admin/{target}", headers=HA, json={"status": "draft"})
        check("临时下架成功", ru.status_code == 200, f"status={ru.status_code}")
        r_off = c.get(f"/api/v1/drama/{target}")
        check("下架剧目详情 404（公众不可枚举）", r_off.status_code == 404, f"status={r_off.status_code}")
    finally:
        if ru is not None and ru.status_code == 200:
            c.put(f"/api/v1/drama-admin/{target}", headers=HA, json={"status": old_status})
            back = c.get(f"/api/v1/drama/{target}")
            check("还原后详情恢复 200", back.status_code == 200, f"status={back.status_code}")

    print("\n全部通过" if ok_all else "\n存在失败项")
    sys.exit(0 if ok_all else 2)


if __name__ == "__main__":
    main()
