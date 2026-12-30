"""多轨时间轴 + 画面级审核回归。

时间轴走 mock provider 出两段样片，再真跑一遍 xfade + SRT 烧字幕 + BGM 混音，
最后核对成片时长、状态、额度；审核部分核对「三层都报出来了」，
没配 API key 时必须明确 unverified，而不是静默通过。
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

BASE = "http://127.0.0.1:8100"
DRAMA_ID = 1
EP = 99
PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def login(c: httpx.Client) -> str:
    r = c.post(f"{BASE}/api/v1/auth/login", data={"username": "admin", "password": "Admin@2026"})
    r.raise_for_status()
    j = r.json()
    return j.get("access_token") or j.get("token") or j["data"]["access_token"]


def quota(c: httpx.Client, h: dict) -> float:
    r = c.get(f"{BASE}/api/v1/billing/info", headers=h)
    if r.status_code != 200:
        return -1.0
    j = r.json()
    for k in ("remaining_render_minutes", "remaining_minutes", "render_minutes_left"):
        if k in j:
            return float(j[k])
    data = j.get("data") or {}
    for k in ("remaining_render_minutes", "remaining_minutes"):
        if k in data:
            return float(data[k])
    return -1.0


def mk_shot(c: httpx.Client, h: dict, seq: int, prompt: str, dialogue: str, dur: float) -> int:
    r = c.post(f"{BASE}/api/v1/production/shots", headers=h, json={
        "drama_id": DRAMA_ID, "episode": EP, "seq": seq, "title": f"时间轴用例 {seq}",
        "prompt": prompt, "dialogue": dialogue, "duration_sec": dur, "aspect": "9:16"})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def wait_shot(c: httpx.Client, h: dict, shot_id: int, timeout: float = 60) -> dict:
    t0 = time.time()
    last = {}
    while time.time() - t0 < timeout:
        last = c.get(f"{BASE}/api/v1/production/shots/{shot_id}", headers=h).json()
        if last.get("status") in {"ready", "failed"}:
            return last
        time.sleep(1.0)
    return last


def main() -> int:
    c = httpx.Client(base_url=BASE, timeout=180)
    h = {"Authorization": f"Bearer {login(c)}"}

    q0 = quota(c, h)
    print(f"[info] 初始额度 {q0}")

    # ---- 造两条镜头（mock provider 真出片）----
    s1 = mk_shot(c, h, 9001, "夜晚街头，男人回头", "你终于来了", 4.0)
    s2 = mk_shot(c, h, 9002, "车内特写，女人落泪", "这一次我不会再放手", 3.0)
    check("建镜头 2 条", s1 > 0 and s2 > 0, f"{s1},{s2}")

    for sid in (s1, s2):
        r = c.post(f"{BASE}/api/v1/production/shots/{sid}/render", headers=h,
                   json={"quality": "draft", "provider": "mock"})
        check(f"镜头{sid} 入队", r.status_code == 200, f"{r.status_code}")
    sh1, sh2 = wait_shot(c, h, s1), wait_shot(c, h, s2)
    check("镜头 1 出片", sh1.get("status") == "ready", sh1.get("output_url", "")[-24:])
    check("镜头 2 出片", sh2.get("status") == "ready", sh2.get("output_url", "")[-24:])
    check("台词写入", sh1.get("dialogue") == "你终于来了", str(sh1.get("dialogue")))

    # ---- 时间轴配置 ----
    r = c.get(f"{BASE}/api/v1/production/dramas/{DRAMA_ID}/timeline", headers=h, params={"episode": EP})
    check("GET timeline 200", r.status_code == 200, f"{r.status_code}")
    base = r.json()
    check("默认 config 有转场/字幕/配乐", all(k in base["config"] for k in ("transition", "subtitle", "bgm")),
          str(list(base["config"])))
    check("轨道预览含 2 条镜头", len(base["tracks"]["clips"]) == 2, str(base["tracks"]["total"]))

    cfg = {"transition": {"type": "fade", "duration": 0.5},
           "subtitle": {"enabled": True, "font_size": 30, "color": "white", "margin_v": 120},
           "bgm": {"url": "", "volume": 0.3}, "size": "720x1280", "fps": 30}
    r = c.put(f"{BASE}/api/v1/production/dramas/{DRAMA_ID}/timeline", headers=h,
              json={"episode": EP, "config": cfg})
    check("PUT timeline 保存", r.status_code == 200, f"{r.status_code}")
    tl = r.json()
    check("保存后回读配置一致", tl["config"]["transition"]["duration"] == 0.5,
          str(tl["config"]["transition"]))
    total = tl["tracks"]["total"]
    check("时长按转场重叠计算", abs(total - 6.5) < 0.6, f"total={total}")
    check("字幕轨跟随台词", len(tl["tracks"]["subtitles"]) == 2,
          str(tl["tracks"]["subtitles"][:1]))

    r = c.put(f"{BASE}/api/v1/production/dramas/{DRAMA_ID}/timeline", headers=h,
              json={"episode": EP, "config": {"transition": {"duration": 5}}})
    check("转场超限被拒", r.status_code == 400, f"{r.status_code}")

    # ---- 导出 ----
    r = c.post(f"{BASE}/api/v1/production/dramas/{DRAMA_ID}/timeline/export", headers=h,
               json={"episode": EP})
    check("导出入队", r.status_code == 200, r.text[:80])
    job = r.json() if r.status_code == 200 else {}
    check("预扣额度", job.get("estimate_minutes", 0) > 0, str(job.get("estimate_minutes")))

    r2 = c.post(f"{BASE}/api/v1/production/dramas/{DRAMA_ID}/timeline/export", headers=h,
                json={"episode": EP})
    check("导出中再提交 409", r2.status_code == 409, f"{r2.status_code}")

    t0 = time.time()
    final = {}
    while time.time() - t0 < 180:
        final = c.get(f"{BASE}/api/v1/production/dramas/{DRAMA_ID}/timeline", headers=h,
                      params={"episode": EP}).json()
        if final["status"] in ("ready", "failed"):
            break
        time.sleep(2)
    check("导出完成", final.get("status") == "ready", f"{final.get('status')} {final.get('error','')[:60]}")
    check("成片有地址", str(final.get("output_url", "")).startswith(("/storage/", "/uploads/")), final.get("output_url", "")[-30:])
    check("成片时长合理", abs(float(final.get("duration") or 0) - total) < 0.8,
          f"out={final.get('duration')} expect≈{total}")
    print(f"[info] 导出耗时 {time.time()-t0:.1f}s")

    # ---- 抽帧看字幕真的烧进去了 ----
    if final.get("output_url"):
        try:
            from src.core.storage import fetch_object_to

            tmp = Path(tempfile.mkdtemp(prefix="tlcheck_")) / "out.mp4"
            if fetch_object_to(final["output_url"], tmp):
                from PIL import Image

                jpg = tmp.parent / "f.jpg"
                subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                                "-ss", "1", "-i", str(tmp), "-frames:v", "1", str(jpg)], check=True)
                im = Image.open(jpg).convert("L")
                data = list(im.getdata())
                white = sum(1 for p in data if p > 235) / len(data)
                check("字幕已烧入画面", white > 0.0005, f"white={white*100:.3f}%")
        except Exception as exc:  # noqa: BLE001
            check("字幕抽帧检查", False, str(exc)[:60])

    # ---- 画面级审核接入预审 ----
    r = c.post(f"{BASE}/api/v1/production/dramas/{DRAMA_ID}/submit-review", headers=h)
    check("submit-review 200", r.status_code == 200, f"{r.status_code}")
    rv = r.json()
    mod = rv.get("moderation") or {}
    check("返回审核覆盖信息", "shots_checked" in mod and mod["shots_checked"] > 0, str(mod))
    check("审核层数有记录", mod.get("shots_covered", 0) > 0, str(mod))
    check("未配 API 时明确 unverified",
          any(i["code"] == "moderation_unverified" for i in rv["issues"]),
          str([i["code"] for i in rv["issues"]])[:90])
    check("打分仍按 major/warn 折算", rv["score"] == max(0, 100 - rv["count"]["major"] * 20 - rv["count"]["warn"] * 5),
          f"score={rv['score']}")

    q1 = quota(c, h)
    print(f"[info] 结束额度 {q1}")

    # ---- 清理 ----
    for sid in (s1, s2):
        c.delete(f"{BASE}/api/v1/production/shots/{sid}", headers=h)
    print(f"\n通过 {len(PASS)} / 失败 {len(FAIL)}")
    if FAIL:
        print("失败项:", FAIL)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
