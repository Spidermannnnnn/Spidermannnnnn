"""钱包账实一致性体检（只读）

校验三件事：
1. wallet.balance 是否等于该钱包最后一条 wallet_record.balance_after
    （流水被手工删除、或并发写入丢失时会出现不一致）
2. 全部流水 amount 之和是否等于 balance
3. 是否出现了超过两位小数 / 负余额的脏数据

用法（工作目录 = backend）：
    ..\\.venv\\Scripts\\python.exe scripts\\check_wallet_consistency.py
"""
from __future__ import annotations

from decimal import Decimal

import psycopg

DSN = "host=127.0.0.1 port=5434 dbname=dh_saas user=postgres password=root"


def main() -> int:
    bad = 0
    conn = psycopg.connect(DSN)
    with conn.cursor() as cur:
        print("=" * 78)
        print(f"{'用户':<6}{'余额':>10}{'末条流水':>12}{'流水累计':>12}{'最后记录':>10}  结论")
        print("-" * 78)

        rows = []
        cur.execute(
            """
            SELECT w.user_id, w.balance,
                   (SELECT balance_after FROM wallet_record WHERE wallet_id = w.id ORDER BY id DESC LIMIT 1) AS last_ba,
                   (SELECT id FROM wallet_record WHERE wallet_id = w.id ORDER BY id DESC LIMIT 1) AS last_id,
                   (SELECT COALESCE(sum(amount), 0) FROM wallet_record WHERE wallet_id = w.id) AS total_amt,
                   (SELECT count(*) FROM wallet_record WHERE wallet_id = w.id) AS cnt
            FROM wallet w ORDER BY w.user_id
            """
        )
        rows = cur.fetchall()

        for uid, bal, last_ba, last_id, total_amt, cnt in rows:
            bal = Decimal(bal or 0)
            issues = []
            if cnt == 0:
                issues.append("无流水")
            else:
                if last_ba is None or Decimal(last_ba) != bal:
                    issues.append(f"末条流水不符")
                if Decimal(total_amt) != bal:
                    issues.append("流水累计≠余额")
            if bal < 0:
                issues.append("负余额")
            if bal != bal.quantize(Decimal("0.01")):
                issues.append("超过两位小数")
            if issues:
                bad += 1
            verdict = "OK" if not issues else " / ".join(issues)
            print(f"{uid:<6}{bal!s:>10}{last_ba!s:>12}{total_amt!s:>12}{last_id!s:>10}  {verdict}")

        print("-" * 78)

        # 订单金额脏数据
        cur.execute(
            """
            SELECT order_no, amount, status FROM recharge_orders
            WHERE amount <= 0 OR amount <> round(amount, 2)
            ORDER BY id DESC LIMIT 20
            """
        )
        od = cur.fetchall()
        print("充值订单金额异常（<=0 或超两位小数）：", od if od else "无")

        cur.execute(
            """
            SELECT id, title, price FROM drama
            WHERE price < 0 OR price <> round(price, 2)
            ORDER BY id
            """
        )
        dd = cur.fetchall()
        print("剧目价格异常：", dd if dd else "无")

        print("=" * 78)
        print("结论：", "全部一致" if bad == 0 else f"{bad} 个钱包存在不一致，请人工核对")
    conn.close()
    return 0 if bad == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
