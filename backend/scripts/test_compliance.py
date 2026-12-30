"""合规模块回归测试"""
import requests

BASE = "http://127.0.0.1:8000/api/v1"


def login(u, p):
    r = requests.post(f"{BASE}/auth/login", data={"username": u, "password": p}, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]


adm = login("admin", "Admin@2026")
H = {"Authorization": f"Bearer {adm}"}

print("=" * 70)
print("1) 后台列表带合规状态")
r = requests.get(f"{BASE}/drama-admin/list", headers=H, params={"size": 10}, timeout=10)
for it in r.json()["list"]:
    print(f"  #{it['id']} {it['title'][:12]:14s} status={it['status']:10s} compliance={it['compliance_status']:15s} filing={it['filing_no']}")

print("\n2) 合规看板")
r = requests.get(f"{BASE}/drama-admin/compliance/summary", headers=H, timeout=10)
s = r.json()
print(f"  strict_mode={s['strict_mode']} published={s['published_total']} "
      f"complete={s['complete_total']} 缺备案号={s['missing_filing_count']} 缺授权={s['missing_license_count']}")
print("  缺备案号清单:", [(x['id'], x['title'][:8]) for x in s['missing_filing']])

print("\n3) 给《龙王归来》补备案号 + 素材授权")
r = requests.put(f"{BASE}/drama-admin/1", headers=H, json={
    "filing_no": "网剧审字（2026）第001号",
    "asset_license": "人脸授权 2026-01-15 签署，配乐 CC0，字体商用授权见附件",
    "compliance_note": "AI 生成内容，已在片尾加标识",
}, timeout=10)
print(f"  HTTP {r.status_code} compliance={r.json().get('compliance_status')}")

print("\n4) 观众端详情携带 AI 标识与备案号")
r = requests.get(f"{BASE}/drama/1", headers=H, timeout=10)
d = r.json()
print(f"  ai_generated={d.get('ai_generated')} ai_label_text={d.get('ai_label_text')} filing_no={d.get('filing_no')}")

print("\n5) 观众端列表每条都有 ai_generated（前端角标用）")
r = requests.get(f"{BASE}/drama/list", headers=H, params={"size": 5}, timeout=10)
print("  ", [(x['id'], x['ai_generated']) for x in r.json()['list']])

print("\n6) 关闭 AI 标识的剧目应返回 ai_label_text=None")
r = requests.put(f"{BASE}/drama-admin/3", headers=H, json={"ai_generated": False, "ai_label_text": None}, timeout=10)
print(f"  PUT HTTP {r.status_code} ai_generated={r.json().get('ai_generated')}")
r = requests.get(f"{BASE}/drama/3", headers=H, timeout=10)
print(f"  详情 ai_generated={r.json().get('ai_generated')} ai_label_text={r.json().get('ai_label_text')}")
# 还原
requests.put(f"{BASE}/drama-admin/3", headers=H, json={"ai_generated": True, "ai_label_text": "本剧由AI生成"}, timeout=10)
print("  已还原为 AI 生成")
print("=" * 70)
