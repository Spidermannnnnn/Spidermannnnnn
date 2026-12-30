"""本轮「完成剩余模块」的 HTTP 回归：新挂载的 9 个 router + SSE + 渲染预扣。

只打 8100（8000 是孤儿 socket 跑旧代码）。脚本自建数据（一条素材、一条剧本）并在结束时删除，
不碰真实剧目/账单。TTS 需要外网（edge-tts / 火山），离线时允许 502，但绝不允许 404/500
——404 说明路由根本没挂上，500 说明代码跑不通。
"""
from __future__ import annotations

import io
import struct
import sys
import wave
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8100"
PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def login(c: httpx.Client, user: str, pwd: str) -> str:
    r = c.post(f"{BASE}/api/v1/auth/login", data={"username": user, "password": pwd})
    r.raise_for_status()
    j = r.json()
    return j.get("access_token") or j.get("token") or j["data"]["access_token"]


def wav_bytes(seconds: float = 0.3) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        frames = b"".join(struct.pack("<h", 0) for _ in range(int(8000 * seconds)))
        w.writeframes(frames)
    return buf.getvalue()


def main() -> int:
    admin = httpx.Client(base_url=BASE, timeout=30)
    viewer = httpx.Client(base_url=BASE, timeout=30)
    ta = login(admin, "admin", "Admin@2026")
    tv = login(viewer, "viewer", "Viewer@2026")
    ha = {"Authorization": f"Bearer {ta}"}
    hv = {"Authorization": f"Bearer {tv}"}

    created_script = None
    try:
        print("\n[1] 套餐/看板租户解析（tenant_of 生效）")
        r = admin.get("/api/v1/plan/plan/list", headers=ha)
        check("GET /api/v1/plan/plan/list（老前端路径）200", r.status_code == 200, str(r.status_code))
        check("返回套餐列表非空", len((r.json().get("data") or [])) >= 1, r.text[:60])
        r = admin.get("/api/v1/billing/info", headers=ha)
        sub = (r.json() or {}).get("subscription") if r.status_code == 200 else None
        check("billing/info 能看到真实订阅（不再是 null）", bool(sub), f"{r.status_code} {str(sub)[:80]}")
        r = admin.get("/api/v1/dashboard/overview", headers=ha)
        check("dashboard/overview 200", r.status_code == 200, str(r.status_code))

        print("\n[2] TTS：voices + generate（离线允许 502，但不许 404/500）")
        r = admin.get("/api/v1/tts/voices", headers=ha)
        check("GET /tts/voices 200", r.status_code == 200, str(r.status_code))
        check("返回音色列表", len(r.json().get("items") or []) >= 3, r.text[:60])
        r = admin.post("/api/v1/tts/generate", headers=ha,
                       json={"text": "这是配音测试。", "voice_id": "zh_female_shuangkuaisisi_moon_bigtts"})
        check("POST /tts/generate 不是 404/500", r.status_code in (200, 502), f"{r.status_code} {r.text[:80]}")
        if r.status_code == 200:
            check("返回 audio_url", bool(r.json().get("audio_url")), r.text[:80])

        print("\n[3] 素材库：list + upload(wav) + delete")
        r = admin.get("/api/v1/material/list", headers=ha)
        check("GET /material/list 200", r.status_code == 200, str(r.status_code))
        files = {"file": ("test_bgm.wav", wav_bytes(), "audio/wav")}
        r = admin.post("/api/v1/material/upload", headers=ha,
                       params={"name": "回归测试BGM", "material_type": "bgm"}, files=files)
        check("POST /material/upload 200", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        if r.status_code == 200:
            item = r.json()["item"]
            check("BGM 时长已解析（audioread 修复验证）", item.get("duration") is not None, str(item.get("duration")))
            check("url 已生成", bool(item.get("url")), item.get("url", "")[:60])
            r = admin.delete(f"/api/v1/material/{item['id']}", headers=ha)
            check("DELETE /material/{id} 200", r.status_code == 200, str(r.status_code))

        print("\n[4] 老渲染任务路由（RenderTask 无 tenant_id 列，原实现必 500）")
        r = admin.get("/api/v1/render", headers=ha)
        check("GET /api/v1/render 200", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
        r = admin.get("/api/v1/render/999999", headers=ha)
        check("GET /api/v1/render/999999 是 404（不是 500）", r.status_code == 404, str(r.status_code))
        r = viewer.get("/api/v1/render/999999", headers=hv)
        check("viewer 同样只看到 404（身份只认 token）", r.status_code == 404, str(r.status_code))

        print("\n[5] 剧本：save/list/detail/delete + ai-gen/render 提示正确")
        r = admin.post("/api/v1/script/save", headers=ha,
                       json={"content": "回归测试剧本：第1集 场景A 台词。", "title": "回归测试剧本"})
        check("POST /script/save 200", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
        if r.status_code == 200:
            created_script = r.json()["script"]["id"]
        r = admin.get("/api/v1/script/list", headers=ha)
        check("GET /script/list 200 且是 dict（不是 ORM 对象）", r.status_code == 200 and isinstance(r.json(), dict), r.text[:80])
        if created_script:
            r = admin.get(f"/api/v1/script/{created_script}", headers=ha)
            check("GET /script/{id} 200", r.status_code == 200, str(r.status_code))
        r = admin.post("/api/v1/script/ai-gen", headers=ha,
                       json={"topic": "回归", "ep_count": 3, "style": "cool"})
        check("POST /script/ai-gen 是 503（缺 DEEPSEEK key，而不是 404）", r.status_code == 503, str(r.status_code))
        r = admin.post("/api/v1/script/render", headers=ha)
        check("POST /script/render 是 410（明确下线，不是假装成功）", r.status_code == 410, str(r.status_code))

        print("\n[6] H5 分享页")
        r = admin.get("/api/v1/h5/play", headers=ha, params={"script_id": created_script or 1})
        check("GET /h5/play 是 200/404（不是 500）", r.status_code in (200, 404), f"{r.status_code} {r.text[:80]}")
        r = admin.get("/api/v1/h5/live", headers=ha, params={"stream_key": "abc"})
        check("GET /h5/live 200", r.status_code == 200, str(r.status_code))

        print("\n[7] 审计日志（分页 + 权限）")
        r = admin.get("/api/v1/audit/log", headers=ha, params={"page": 1, "size": 5})
        check("admin GET /audit/log 200", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
        if r.status_code == 200:
            j = r.json()
            check("返回 total/items/page/size", all(k in j for k in ("total", "items", "page", "size")), str(list(j)))
        r = viewer.get("/api/v1/audit/log", headers=hv)
        check("viewer 无 audit:read → 403", r.status_code == 403, str(r.status_code))

        print("\n[8] CDN 签名（原来匿名可签，现在要权限 + 时长钳制）")
        r = admin.get("/api/v1/cdn/sign", headers=ha, params={"path": "/storage/drama-assets/a.mp4"})
        check("admin GET /cdn/sign 200", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
        r = viewer.get("/api/v1/cdn/sign", headers=hv, params={"path": "/storage/x.mp4"})
        check("viewer 无 cdn:sign → 403", r.status_code == 403, str(r.status_code))
        r = admin.get("/api/v1/cdn/sign", headers=ha, params={"path": "/storage/x.mp4", "expire_sec": 99999999})
        check("超长 expire 被拒 400", r.status_code == 400, str(r.status_code))
        r = admin.get("/api/v1/cdn/sign", headers=ha, params={"path": "../etc/passwd"})
        check("路径穿越被拒 400", r.status_code == 400, str(r.status_code))

        print("\n[9] 渲染任务预扣：额度不足要 400，且不产生扣费")
        bal_before = admin.get("/api/v1/billing/info", headers=ha).json()["subscription"]["remaining_render_minutes"]
        r = admin.post("/api/v1/drama-render/create", headers=ha,
                       json={"name": "超额回归任务", "flow_graph": {"nodes": [], "edges": []}, "estimate_minutes": 999})
        check("超额提交 → 400", r.status_code == 400, f"{r.status_code} {r.text[:80]}")
        bal_after = admin.get("/api/v1/billing/info", headers=ha).json()["subscription"]["remaining_render_minutes"]
        check("余额未变（无黑账）", float(bal_before) == float(bal_after), f"{bal_before} → {bal_after}")
        if r.status_code == 400:
            # 该任务应被标 failed 而不是留 pending
            lst = admin.get("/api/v1/drama-render/list", headers=ha)
            if lst.status_code == 200:
                items = lst.json() if isinstance(lst.json(), list) else lst.json().get("items", [])
                bad = [t for t in items if t.get("name") == "超额回归任务"]
                check("超额任务落库且状态 failed（不留悬空 pending）",
                      bool(bad) and bad[0].get("status") == "failed", str(bad[:1])[:120])

        print("\n[10] SSE 端点不再 404")
        r = admin.get("/sse/_stats", headers=ha)
        check("GET /sse/_stats 200", r.status_code == 200, str(r.status_code))
    finally:
        if created_script:
            admin.delete(f"/api/v1/script/{created_script}", headers=ha)
        admin.close()
        viewer.close()

    print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
    if FAIL:
        print("失败项：" + "、".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
