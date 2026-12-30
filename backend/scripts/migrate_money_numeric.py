"""金额列精度迁移：double precision → NUMERIC(12,2)

背景：钱包余额等金额列一直是 double，扣几次款就会积累浮点尾巴
（实测 20.1 扣 19.9 得到 0.200000000000003），后台对账与导出口径会失真。

本脚本做的事：
1. 把下面列出的「金额列」类型改成 NUMERIC(12,2)，迁移时按四舍五入取整到分；
2. 迁移前把受影响表的原值导出到 backend/backup/money_<时间戳>.json，便于核对；
3. 幂等：已经是 numeric 的列会跳过，可重复执行。

用法（工作目录必须是 backend）：
    ..\\.venv\\Scripts\\python.exe scripts\\migrate_money_numeric.py
    ..\\.venv\\Scripts\\python.exe scripts\\migrate_money_numeric.py --dry-run
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import psycopg

DB_DSN = "host=127.0.0.1 port=5434 dbname=dh_saas user=postgres password=root"
BACKUP_DIR = Path(__file__).resolve().parents[1] / "backup"

# (表, 列) —— 只改真正的金额列；配额/时长/进度/音量等保持 double
MONEY_COLUMNS = [
    ("bill", "amount"),
    ("bill_records", "amount"),
    ("drama", "price"),
    ("drama_purchase", "amount"),
    ("gift_record", "price"),
    ("package_plan", "price"),
    ("plans", "price_month"),
    ("plans", "price_year"),
    ("recharge_orders", "amount"),
    ("wallet", "balance"),
    ("wallet", "frozen"),
    ("wallet", "total_recharge"),
    ("wallet", "total_consume"),
    ("wallet_record", "amount"),
    ("wallet_record", "balance_after"),
]

TARGET = "numeric(12,2)"


def column_type(cur, table: str, column: str) -> str | None:
    cur.execute(
        """
        SELECT data_type FROM information_schema.columns
        WHERE table_schema='public' AND table_name=%s AND column_name=%s
        """,
        (table, column),
    )
    row = cur.fetchone()
    return row[0] if row else None


def table_exists(cur, table: str) -> bool:
    cur.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name=%s",
        (table,),
    )
    return cur.fetchone() is not None


def backup(cur, tables: list[str]) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = BACKUP_DIR / f"money_{stamp}.json"
    snapshot = {}
    for t in tables:
        cur.execute(f"SELECT * FROM {t} ORDER BY 1")
        cols = [d.name for d in cur.description]
        snapshot[t] = [dict(zip(cols, [str(v) if v is not None else None for v in row])) for row in cur.fetchall()]
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main() -> int:
    dry = "--dry-run" in sys.argv

    conn = psycopg.connect(DB_DSN, autocommit=False)
    try:
        with conn.cursor() as cur:
            pending = []
            for table, column in MONEY_COLUMNS:
                if not table_exists(cur, table):
                    print(f"  跳过 {table}.{column}（表不存在）")
                    continue
                dtype = column_type(cur, table, column)
                if dtype is None:
                    print(f"  跳过 {table}.{column}（列不存在）")
                    continue
                if dtype == "numeric":
                    print(f"  已迁移 {table}.{column}（{dtype}）")
                    continue
                pending.append((table, column, dtype))

            if not pending:
                print("\n所有金额列已是 numeric，无需迁移。")
                return 0

            print(f"\n待迁移 {len(pending)} 列：")
            for t, c, d in pending:
                print(f"  {t}.{c}  {d} → {TARGET}")

            if dry:
                print("\n--dry-run：只检查不执行。")
                return 0

            tables = sorted({t for t, _, _ in pending})
            bpath = backup(cur, tables)
            print(f"\n已备份 {len(tables)} 张表原值 → {bpath}")

            for table, column, _ in pending:
                cur.execute(
                    f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {TARGET} "
                    f"USING round({column}::numeric, 2)"
                )
                print(f"  ✅ {table}.{column} → {TARGET}")
            conn.commit()
            print("\n迁移完成（已提交）")

            # 迁移后校验
            bad = 0
            for table, column in MONEY_COLUMNS:
                if not table_exists(cur, table):
                    continue
                if column_type(cur, table, column) != "numeric":
                    print(f"  ⚠️ {table}.{column} 类型仍非 numeric")
                    bad += 1
            print("校验结果：", "全部为 numeric(12,2)" if bad == 0 else f"{bad} 列异常")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
