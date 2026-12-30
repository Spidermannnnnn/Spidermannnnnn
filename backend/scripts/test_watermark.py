"""水印导出回归测试
覆盖：环境自检、本地源、HTTP 源、apply 回写、批量、错误分支。
测试完成后自动清理临时剧目。
"""
import os
import time

import requests

BASE = "http://127.0.0.1:8000/api/v1"
LOCAL_SRC = r"C:\Users\HP\AppData\Local\Temp\wm_test\src.mp4"
HTTP_SRC = "https://media.w3.org/2010/05/sintel/trailer.mp4"


def login():
    r = requests.post(f"{BASE}/auth/login", data={"username": "admin", "password": "Admin@2026"}, timeout=10)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


H = login()

print("=" * 72)
print("1) 环境自检")
r = requests.get(f"{BASE}/compliance/watermark/check", headers=H, timeout=20)
d = r.json()
print(f"   ok={d['ok']} ffmpeg={d['ffmpeg']}")
print(f"   font={d['font']} 可写临时目录={d['tmp_writable']}")

print("\n2) 本地源叠标（apply=False，不改成片地址）")
t = time.time()
r = requests.post(f"{BASE}/compliance/watermark", headers=H,
                  json={"drama_id": 1, "source": LOCAL_SRC, "position": "bottom_right"}, timeout=300)
d = r.json()
print(f"   HTTP {r.status_code} 耗时 {time.time()-t:.1f}s")
print(f"   url={d.get('url')} 尺寸={d.get('width')}x{d.get('height')} 时长={d.get('duration')}s")
print(f"   source_type={d.get('source_type')} applied={d.get('applied')} local={d.get('local_path')}")

print("\n3) HTTP 源叠标（走下载分支，用剧目自带 w3.org 成片地址）")
t = time.time()
r = requests.post(f"{BASE}/compliance/watermark", headers=H,
                  json={"drama_id": 1, "position": "bottom_left"}, timeout=600)
d = r.json()
print(f"   HTTP {r.status_code} 耗时 {time.time()-t:.1f}s")
if r.status_code == 200:
    print(f"   url={d.get('url')} 来源={d.get('source_type')} 尺寸={d.get('width')}x{d.get('height')} 时长={d.get('duration')}s")
else:
    print("   失败：", d.get("detail", d)[:200])

print("\n4) 新建临时剧目 + apply=True 验证回写成片地址")
r = requests.post(f"{BASE}/drama-admin", headers=H, json={
    "title": "水印测试_待删", "price": 0, "status": "draft", "sort": 0,
    "cover": None, "final_video_url": LOCAL_SRC, "free_preview_sec": 5,
    "description": "水印回归用，测完删除", "ai_generated": True, "ai_label_text": "本剧由AI生成",
}, timeout=15)
did = r.json()["id"]
print(f"   临时剧目 id={did}")

r = requests.post(f"{BASE}/compliance/watermark", headers=H,
                  json={"drama_id": did, "apply": True, "position": "bottom_center"}, timeout=300)
d = r.json()
print(f"   叠标 HTTP {r.status_code} applied={d.get('applied')} old_url={d.get('old_url')}")
print(f"   新成片地址={d.get('url')}")

r = requests.get(f"{BASE}/drama-admin/list", headers=H, params={"keyword": "水印测试"}, timeout=15)
row = r.json()["list"][0]
print(f"   库内 final_video_url={row['final_video_url']}")
print(f"   合规备注末行={(row.get('compliance_note') or '').splitlines()[-1:]}")

print("\n5) 批量接口（同一剧目 + 不存在 id，验证逐项容错）")
r = requests.post(f"{BASE}/compliance/watermark/batch", headers=H,
                  json={"drama_ids": [did, 999], "apply": False}, timeout=600)
d = r.json()
print(f"   HTTP {r.status_code} total={d.get('total')} success={d.get('success')}")
for it in d.get("results", []):
    print(f"   - id={it['drama_id']} ok={it['ok']} {it.get('url') or it.get('error')}")

print("\n6) 错误分支")
# 6.1 不存在的剧目
r = requests.post(f"{BASE}/compliance/watermark", headers=H, json={"drama_id": 9999}, timeout=20)
print(f"   不存在剧目 → HTTP {r.status_code} {r.json().get('detail')}")
# 6.2 本地源不存在
r = requests.post(f"{BASE}/compliance/watermark", headers=H,
                  json={"drama_id": 1, "source": r"Z:\nope.mp4"}, timeout=20)
print(f"   源不存在 → HTTP {r.status_code} {r.json().get('detail')}")
# 6.3 非法位置
r = requests.post(f"{BASE}/compliance/watermark", headers=H,
                  json={"drama_id": 1, "source": LOCAL_SRC, "position": "middle"}, timeout=20)
print(f"   非法位置 → HTTP {r.status_code} {r.json().get('detail')}")
# 6.4 超量批量
r = requests.post(f"{BASE}/compliance/watermark/batch", headers=H,
                  json={"drama_ids": list(range(1, 13))}, timeout=20)
print(f"   批量 12 部 → HTTP {r.status_code} {r.json().get('detail')}")

print("\n7) 清理临时剧目")
r = requests.delete(f"{BASE}/drama-admin/{did}", headers=H, timeout=15)
print(f"   删除 HTTP {r.status_code} {r.text[:80]}")
r = requests.get(f"{BASE}/drama-admin/list", headers=H, params={"size": 20}, timeout=15)
print("   现有剧目:", [(it["id"], it["title"][:10]) for it in r.json()["list"]])
print("=" * 72)
