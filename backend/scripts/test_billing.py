"""计费与套餐回归（后台 /billing 页对应的后端契约）

覆盖：
1. GET  /api/v1/billing/info      —— 余额 / 套餐 / 订阅 / 流水
2. POST /api/v1/billing/buy       —— cycle 校验、套餐不存在、余额不足、免费套餐开通
3. POST /api/v1/recharge          —— 下单（amount 只需一个字段，其余按登录用户兜底）
4. GET  /api/v1/recharge/{no}/status、POST /recharge/mock-pay —— 支付到账

约定：脚本自己回滚资金。充值走 mock 通道到账后，用 /wallet/adjust 反向调整，
余额回到起始值才算通过；会留下两条带「自动化测试回滚」备注的流水，便于审计。

用法（CWD=backend）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_billing.py --base http://127.0.0.1:8100
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

USER = "admin"
PASSWORD = "Admin@2026"
FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name} {extra}")
        FAILS.append(name)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8100")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    with httpx.Client(base_url=base, timeout=20) as c:
        r = c.post("/api/v1/auth/login", data={"username": USER, "password": PASSWORD})
        if r.status_code != 200:
            print("登录失败", r.status_code, r.text[:200])
            return 2
        token = r.json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}

        print("== 1. billing/info ==")
        info = c.get("/api/v1/billing/info", headers=h)
        check("info 200", info.status_code == 200, info.text[:200])
        body = info.json()
        start_balance = round(float(body["balance"]), 2)
        check("余额字段为数字", isinstance(body.get("balance"), (int, float)))
        check("套餐 4 条", len(body.get("packages", [])) == 4, str(len(body.get("packages", []))))
        check("套餐含月/年价", all("price_month" in p and "price_year" in p for p in body["packages"]))
        check("流水带中文类型", all("type_label" in b for b in body.get("bills", [])))
        check("额度记录可取", isinstance(body.get("usage"), list))
        print(f"     起始余额 {start_balance}")

        print("== 2. buy 拦截分支 ==")
        bad_cycle = c.post("/api/v1/billing/buy", headers=h, json={"plan_id": 2, "cycle": "weekly"})
        check("非法 cycle 400", bad_cycle.status_code == 400, bad_cycle.text[:200])
        missing = c.post("/api/v1/billing/buy", headers=h, json={"plan_id": 9999, "cycle": "month"})
        check("套餐不存在 404", missing.status_code == 404, missing.text[:200])
        poor = c.post("/api/v1/billing/buy", headers=h, json={"plan_id": 4, "cycle": "month"})
        check("余额不足 400", poor.status_code == 400, poor.text[:200])
        check("余额不足提示含金额", "余额不足" in poor.text and "899" in poor.text, poor.text[:200])
        w = c.get("/api/v1/wallet", headers=h)
        check("失败不扣款", round(float(w.json()["balance"]), 2) == start_balance)

        print("== 3. recharge 下单 ==")
        order = c.post("/api/v1/recharge", headers=h, json={"amount": 200})
        check("下单 200", order.status_code == 200, order.text[:300])
        o = order.json()
        check("单号生成", bool(o.get("order_no")))
        check("pay_params=mock", o.get("pay_params", {}).get("provider") == "mock", str(o.get("pay_params"))[:200])
        st = c.get(f"/api/v1/recharge/{o['order_no']}/status", headers=h)
        check("支付前 pending", st.json()["status"] == "pending", st.text[:200])

        print("== 4. mock 支付到账 ==")
        pay = c.post(f"/api/v1/recharge/mock-pay?order_no={o['order_no']}", headers=h)
        check("mock-pay 200", pay.status_code == 200, pay.text[:200])
        check("到账金额正确", round(float(pay.json()["balance"]), 2) == round(start_balance + 200, 2), pay.text[:200])
        st2 = c.get(f"/api/v1/recharge/{o['order_no']}/status", headers=h)
        check("支付后 success", st2.json()["status"] == "success", st2.text[:200])

        print("== 5. 免费套餐开通（不动余额）==")
        free = c.post("/api/v1/billing/buy", headers=h, json={"plan_id": 1, "cycle": "month"})
        check("免费套餐 200", free.status_code == 200, free.text[:200])
        fb = free.json()
        check("免费套餐价格 0", float(fb["price"]) == 0.0, str(fb.get("price")))
        check("当前套餐已生效", fb.get("plan_id") == 1)
        w2 = c.get("/api/v1/wallet", headers=h)
        check("免费套餐不扣款", round(float(w2.json()["balance"]), 2) == round(start_balance + 200, 2))

        print("== 6. 回滚资金 ==")
        adj = c.post(
            "/api/v1/wallet/adjust",
            headers=h,
            json={"amount": -200, "remark": "自动化测试回滚（test_billing.py）"},
        )
        check("回滚 200", adj.status_code == 200, adj.text[:200])
        check("余额回到起始值", round(float(adj.json()["balance"]), 2) == start_balance, adj.text[:200])

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
