"""剧目合规字段迁移（幂等，可重复执行）

新增列：
  filing_no         备案号
  ai_generated      是否 AI 生成（默认 true）
  ai_label_text     AI 标识文案
  asset_license     素材授权说明
  compliance_note   合规备注

用法（工作目录 = backend）：
    ..\\.venv\\Scripts\\python.exe scripts\\migrate_drama_compliance.py
"""
from __future__ import annotations

import psycopg

DSN = "host=127.0.0.1 port=5434 dbname=dh_saas user=postgres password=root"

COLUMNS = [
    ("filing_no", "VARCHAR(64)"),
    ("ai_generated", "BOOLEAN NOT NULL DEFAULT true"),
    ("ai_label_text", "VARCHAR(128) DEFAULT '本剧由AI生成'"),
    ("asset_license", "VARCHAR(512)"),
    ("compliance_note", "TEXT"),
]


def main() -> int:
    conn = psycopg.connect(DSN, autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name='drama'"
            )
            existing = {r[0] for r in cur.fetchall()}
            for name, ddl in COLUMNS:
                if name in existing:
                    print(f"  已存在 drama.{name}")
                    continue
                cur.execute(f"ALTER TABLE drama ADD COLUMN {name} {ddl}")
                print(f"  ✅ 新增 drama.{name} {ddl}")
            conn.commit()

            cur.execute("SELECT COUNT(*) FROM drama")
            print("drama 行数：", cur.fetchone()[0])
            cur.execute("SELECT id, title, filing_no, ai_generated, ai_label_text FROM drama ORDER BY id")
            for row in cur.fetchall():
                print("  ", row)
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
