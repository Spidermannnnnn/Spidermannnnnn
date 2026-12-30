"""金额精度改造回归测试（Decimal + NUMERIC(12,2)）"""
import json
import requests

BASE = "http://127.0.0.1:8000/api/v1"


def login(u, p):
    r = requests.post(f"{BASE}/auth/login", data={"username": u, "password": p}, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]


def h(t):
    return {"Authorization": f"Bearer {t}"}


adm = login("admin", "Admin@2026")
vw = login("viewer", "Viewer@2026")

print("=" * 60)
print("1) 钱包查询类型与展示")
for name, tok in (("admin", adm), ("viewer", vw)):
    r = requests.get(f"{BASE}/wallet", headers=h(tok), timeout=10)
    print(f"  {name:6s} HTTP {r.status_code}  body={r.text[:120]}")

print("\n2) 0.1 十次累加（经典浮点地狱场景）")
before = requests.get(f"{BASE}/wallet", headers=h(adm), timeout=10).json()["balance"]
print(f"  起始余额 = {before}")
for i in range(10):
    r = requests.post(f"{BASE}/wallet/adjust", headers=h(adm), json={"amount": 0.1, "remark": f"精度测试 {i+1}"}, timeout=10)
    if r.status_code != 200:
        print(f"  第 {i+1} 次失败：{r.status_code} {r.text[:150]}")
        break
after = requests.get(f"{BASE}/wallet", headers=h(adm), timeout=10).json()["balance"]
print(f"  加 10 次 0.1 后余额 = {after!r}")
expected = float(round(before + 1.0, 2))
print(f"  期望 = {expected}  → {'✅ 精确' if abs(after - expected) < 1e-9 else '❌ 有误差'}")

print("\n3) 扣回 1.00（负值扣减）")
r = requests.post(f"{BASE}/wallet/adjust", headers=h(adm), json={"amount": -1.0, "remark": "精度测试回滚"}, timeout=10)
print(f"  HTTP {r.status_code} body={r.text[:120]}")
back = requests.get(f"{BASE}/wallet", headers=h(adm), timeout=10).json()["balance"]
print(f"  回到 = {back!r} → {'✅ 与起始一致' if abs(back - before) < 1e-9 else '❌ 不一致'}")

print("\n4) 充值 → 模拟支付 → 解锁（含 1/3 元价格测试）")
# 建一个 ¥0.33 测试剧目
r = requests.post(f"{BASE}/drama-admin", headers=h(adm), json={
    "title": "精度测试剧_待删", "price": 0.33, "status": "published", "sort": 0,
    "cover": "https://picsum.photos/seed/prec/480/640",
    "final_video_url": "https://media.w3.org/2010/05/sintel/trailer.mp4",
    "free_preview_sec": 10, "description": "金额精度回归用，测完删除",
}, timeout=10)
drama_id = r.json()["id"]
print(f"  建剧目 id={drama_id} price={r.json()['price']!r}")

r = requests.post(f"{BASE}/recharge", headers=h(vw), json={"tenant_id": 0, "user_id": 2, "amount": 10.0, "pay_method": "wxpay"}, timeout=10)
print(f"  下单 HTTP {r.status_code}")
order = r.json()
print(f"  下单 amount={order['amount']!r} order_no={order['order_no']}")
r = requests.post(f"{BASE}/recharge/mock-pay", headers=h(vw), params={"order_no": order["order_no"]}, timeout=10)
print(f"  mock-pay → {r.text[:140]}")
bal = requests.get(f"{BASE}/wallet", headers=h(vw), timeout=10).json()["balance"]
print(f"  viewer 余额 = {bal!r}  期望 10.20 → {'✅' if abs(bal-10.2) < 1e-9 else '❌'}")

r = requests.post(f"{BASE}/pay/create", headers=h(vw), json={"drama_id": drama_id}, timeout=10)
print(f"  解锁 0.33 → HTTP {r.status_code} {r.text[:160]}")
bal2 = requests.get(f"{BASE}/wallet", headers=h(vw), timeout=10).json()["balance"]
print(f"  viewer 余额 = {bal2!r}  期望 9.87 → {'✅' if abs(bal2-9.87) < 1e-9 else '❌'}")

print("\n5) 流水金额是否为两位小数")
r = requests.get(f"{BASE}/wallet_record", headers=h(vw), timeout=10)
print(f"  HTTP {r.status_code} {r.text[:220]}")

print("\n6) 清理：删测试剧目、viewer 扣回 10 元")
r = requests.delete(f"{BASE}/drama-admin/{drama_id}", headers=h(vw), timeout=10)
print(f"  删剧目 HTTP {r.status_code}")
r2 = requests.delete(f"{BASE}/drama-admin/{drama_id}", headers=h(adm), timeout=10)
print(f"  删剧目(admin) HTTP {r2.status_code}")
# viewer 把充的 10 扣掉，恢复到 0.20
for amt in (-9.87, -0.13):
    requests.post(f"{BASE}/wallet/adjust", headers=h(adm), json={"amount": amt, "user_id": 2, "remark": "回归还原"}, timeout=10)
print("  viewer 最终余额 =", requests.get(f"{BASE}/wallet", headers=h(vw), timeout=10).json()["balance"])
print("  admin  最终余额 =", requests.get(f"{BASE}/wallet", headers=h(adm), timeout=10).json()["balance"])
print("=" * 60)
