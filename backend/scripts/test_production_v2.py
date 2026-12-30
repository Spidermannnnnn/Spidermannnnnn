"""创作生产线 v2 回归：资产库 / 分镜 / 样片成片 / 局部重拍 / 预审 / provider 健康。

不碰真实剧目数据以外的写入：资产与镜头都是本脚本自建、结束时删除。
渲染走 mock provider（本地 ffmpeg 合成），不需要 GPU、不需要外部 key，
所以这组用例在任何一台开发机上都能跑通——这正是 provider 抽象的意义。
"""
from __future__ import annotations

import time

import httpx

BASE = "http://127.0.0.1:8100"
DRAMA_ID = 1
PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def login(c: httpx.Client, user: str, pwd: str) -> str:
    r = c.post(f"{BASE}/api/v1/auth/login", data={"username": user, "password": pwd})
    r.raise_for_status()
    j = r.json()
    return j.get("access_token") or j.get("token") or j["data"]["access_token"]


def wait_shot(c: httpx.Client, h: dict, shot_id: int, timeout: float = 40.0) -> dict:
    t0 = time.time()
    last = {}
    while time.time() - t0 < timeout:
        r = c.get(f"{BASE}/api/v1/production/shots/{shot_id}", headers=h)
        last = r.json()
        if last.get("status") in {"ready", "failed"}:
            return last
        time.sleep(1.0)
    return last


def main() -> int:
    c = httpx.Client(base_url=BASE, timeout=60)
    token = login(c, "admin", "Admin@2026")
    h = {"Authorization": f"Bearer {token}"}
    asset_ids, shot_ids = [], []

    try:
        print("\n[1] provider 健康与成本口径")
        r = c.get("/api/v1/production/providers", headers=h)
        check("GET /providers 200", r.status_code == 200, str(r.status_code))
        health = (r.json() or {}).get("health") or {}
        check("mock 可用（开发环境）", bool(health.get("mock", {}).get("available")), str(health.get("mock")))
        check("api 未配置时明确报不可用", "未配置" in str(health.get("api", {}).get("reason")), str(health.get("api")))

        print("\n[2] 资产库：角色 / 场景")
        r = c.post("/api/v1/production/assets", headers=h, json={
            "kind": "character", "name": "林晚", "drama_id": DRAMA_ID,
            "description": "28岁女性，短发，深色风衣，冷淡气质",
            "ref_images": ["/storage/drama-assets/ref/linwan.png"],
            "voice_id": "zh-CN-XiaoxiaoNeural",
            "meta": {"gender": "female", "outfit": "深色风衣", "seed": 1024},
        })
        check("POST 角色资产 200", r.status_code == 200, r.text[:120])
        if r.status_code == 200:
            asset_ids.append(r.json()["id"])
        r = c.post("/api/v1/production/assets", headers=h, json={
            "kind": "scene", "name": "雨夜天台", "drama_id": DRAMA_ID,
            "description": "城市夜景，霓虹，湿地面反光",
        })
        check("POST 场景资产 200", r.status_code == 200, r.text[:120])
        if r.status_code == 200:
            asset_ids.append(r.json()["id"])

        r = c.get("/api/v1/production/assets", headers=h, params={"drama_id": DRAMA_ID})
        check("GET 资产列表 200 且非空", r.status_code == 200 and len(r.json().get("data") or []) >= 2,
              f"{r.status_code} n={len((r.json() or {}).get('data') or [])}")
        r = c.post("/api/v1/production/assets", headers=h, json={"kind": "unknown", "name": "x"})
        check("非法 kind 被 400 拒绝", r.status_code == 400, str(r.status_code))
        r = c.patch(f"/api/v1/production/assets/{asset_ids[0]}", headers=h,
                    json={"meta": {"gender": "female", "outfit": "米色风衣", "seed": 1024}})
        check("PATCH 资产 200", r.status_code == 200 and r.json()["meta"]["outfit"] == "米色风衣", r.text[:100])

        print("\n[3] 分镜：建 2 条镜头并绑定资产")
        r = c.post("/api/v1/production/shots", headers=h, json={
            "drama_id": DRAMA_ID, "episode": 1, "title": "开场", "prompt": "雨夜天台，女人背对镜头抽烟，霓虹反光",
            "duration_sec": 4.0, "aspect": "9:16",
            "character_ids": [asset_ids[0]], "scene_id": asset_ids[1],
        })
        check("POST 镜头 200（seq 自动 =1）", r.status_code == 200 and r.json()["seq"] == 1, r.text[:120])
        if r.status_code == 200:
            shot_ids.append(r.json()["id"])
        r = c.post("/api/v1/production/shots", headers=h, json={
            "drama_id": DRAMA_ID, "episode": 1, "title": "回头", "prompt": "她回头，眼神冷冽，镜头缓慢推近",
            "duration_sec": 3.0, "character_ids": [asset_ids[0]],
        })
        check("POST 第 2 条镜头 seq=2", r.status_code == 200 and r.json()["seq"] == 2, r.text[:120])
        if r.status_code == 200:
            shot_ids.append(r.json()["id"])
        r = c.post("/api/v1/production/shots", headers=h, json={
            "drama_id": DRAMA_ID, "prompt": "x", "duration_sec": 45})
        check("超过 30 秒被 400 拒绝", r.status_code == 400, str(r.status_code))

        print("\n[4] 样片：draft 出片 + 轮询 + 落库")
        r = c.post(f"/api/v1/production/shots/{shot_ids[0]}/render", headers=h,
                   json={"quality": "draft", "provider": "mock"})
        check("POST render 200 且进入 queued", r.status_code == 200 and r.json()["status"] == "queued", r.text[:120])
        est = r.json().get("estimate_minutes")
        check("按镜头时长折算额度（4s draft ≈ 0.03→下限 0.05）", abs(float(est or 0) - 0.05) < 1e-6, str(est))
        r2 = c.post(f"/api/v1/production/shots/{shot_ids[0]}/render", headers=h, json={"quality": "draft"})
        check("并发重复提交被 409 拒绝", r2.status_code == 409, str(r2.status_code))

        s = wait_shot(c, h, shot_ids[0])
        check("draft 任务完成 status=ready", s.get("status") == "ready", str(s)[:160])
        check("产出地址已落库", bool(s.get("output_url")), str(s.get("output_url")))
        check("version 从 1 递增到 2", int(s.get("version") or 0) >= 2, str(s.get("version")))

        print("\n[5] 局部重拍：只重跑这一条，version 再 +1")
        before = s.get("output_url")
        r = c.post(f"/api/v1/production/shots/{shot_ids[0]}/rerender", headers=h,
                   json={"quality": "final", "provider": "mock"})
        check("POST rerender 200 且 queued", r.status_code == 200 and r.json()["status"] == "queued", r.text[:120])
        s2 = wait_shot(c, h, shot_ids[0], timeout=90)
        check("重拍完成 status=ready", s2.get("status") == "ready", str(s2)[:160])
        check("version 继续递增（样片→成片）", int(s2.get("version") or 0) >= 3, str(s2.get("version")))
        check("产出地址已更新", s2.get("output_url") != before, f"{before} -> {s2.get('output_url')}")

        print("\n[6] 预审：有镜头没出片时不允许通过")
        r = c.post(f"/api/v1/production/dramas/{DRAMA_ID}/submit-review", headers=h)
        check("submit-review 200", r.status_code == 200, r.text[:120])
        j = r.json()
        codes = [i["code"] for i in j.get("issues") or []]
        check("未出片镜头被判 major 并驳回", j["status"] == "rejected" and "shot_not_ready" in codes,
              f"{j['status']} {codes}")
        check("分数按问题扣分（0-100）", 0 <= j["score"] < 100, str(j["score"]))

        print("\n[7] 补齐第 2 条镜头后再审")
        r = c.post(f"/api/v1/production/shots/{shot_ids[1]}/render", headers=h,
                   json={"quality": "draft", "provider": "mock"})
        check("第 2 条镜头提交 200", r.status_code == 200, r.text[:100])
        s3 = wait_shot(c, h, shot_ids[1])
        check("第 2 条镜头 ready", s3.get("status") == "ready", str(s3)[:120])
        r = c.post(f"/api/v1/production/dramas/{DRAMA_ID}/submit-review", headers=h)
        j = r.json()
        mod = j.get("moderation") or {}
        majors = [i for i in j.get("issues") or [] if i["level"] == "major"]
        # fail-closed 语义：没配审核端点时，剩下的 major 只能是"没审成"，不是内容违规
        gap_codes = {"moderation_unverified", "moderation_api_error", "moderation_fetch_failed"}
        rule_codes = {"no_shot", "shot_not_ready", "no_ai_label"}
        real_majors = [i for i in majors if i["code"] not in gap_codes and i["code"] not in rule_codes]
        check("全部就绪后无内容违规 major", len(real_majors) == 0, str(real_majors)[:120])
        check("未配审核端点 → pending（不静默通过）",
              j["status"] == "pending" and mod.get("verdict") == "unverified",
              f"{j['status']}/{mod.get('verdict')}")
        r = c.post(f"/api/v1/production/reviews/{j['id']}/decide", headers=h,
                   json={"status": "approved", "note": "回归：人工复核通过"})
        check("人工复核可裁决", r.status_code == 200, str(r.status_code))
        check("复核后 status=approved", (r.json() or {}).get("status") == "approved")
        r = c.get(f"/api/v1/production/shots/{shot_ids[0]}", headers=h)
        check("通过后镜头状态置 approved", r.json().get("status") == "approved", r.json().get("status"))
        r = c.get(f"/api/v1/production/dramas/{DRAMA_ID}/reviews", headers=h)
        check("预审历史可查（≥2 条）", r.status_code == 200 and len(r.json()["data"]) >= 2,
              str(len((r.json() or {}).get("data") or [])))

        print("\n[8] 列表汇总")
        r = c.get("/api/v1/production/shots", headers=h, params={"drama_id": DRAMA_ID, "episode": 1})
        sm = (r.json() or {}).get("summary") or {}
        check("summary 统计镜头数与总时长", sm.get("count", 0) >= 2 and sm.get("total_duration", 0) >= 7,
              str(sm))

    finally:
        print("\n[9] 清理自建数据")
        for sid in shot_ids:
            c.delete(f"/api/v1/production/shots/{sid}", headers=h)
        for aid in asset_ids:
            c.delete(f"/api/v1/production/assets/{aid}", headers=h)
        r = c.get("/api/v1/production/shots", headers=h, params={"drama_id": DRAMA_ID})
        left = [x for x in (r.json().get("data") or []) if x["id"] in shot_ids]
        check("自建镜头已清理", not left, str([x["id"] for x in left]))

    print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
    if FAIL:
        print("失败项：", FAIL)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
