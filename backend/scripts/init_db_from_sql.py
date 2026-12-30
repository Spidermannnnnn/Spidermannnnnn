"""
用 SQL 脚本初始化数据库（幂等安全版）

流程：
1. 连到 postgres 库，检查目标库是否存在，不存在则 CREATE DATABASE
2. 连到目标库，执行 docs/schema.sql 全文（建 47 张表 + 索引 + 基础种子数据）
3. 校验：表数量、字段数量、种子数据行数

用法：
    cd E:\\Project\\ai_drama_saas\\backend
    & ".\\..\\.venv\\Scripts\\python.exe" scripts\\init_db_from_sql.py
    & ".\\..\\.venv\\Scripts\\python.exe" scripts\\init_db_from_sql.py --db dh_saas_temp   # 建到临时库试跑

注意：目标库若已存在表，脚本会因 "relation already exists" 中断 —— 这是有意的，
      避免误改生产库结构。全新环境请先建空库再跑本脚本。
"""
import argparse
import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)
os.chdir(BACKEND_DIR)

import psycopg  # noqa: E402

from src.config import settings  # noqa: E402


def parse_db_url(url: str):
    """从 SQLAlchemy URL 里解出 psycopg 连接参数。"""
    clean = url.split("://", 1)[1]
    creds, rest = clean.split("@", 1)
    user, _, password = creds.partition(":")
    hostport, _, dbname = rest.partition("/")
    host, _, port = hostport.partition(":")
    return {
        "host": host,
        "port": int(port or 5432),
        "user": user,
        "password": password.replace("%40", "@"),
        "dbname": dbname.split("?")[0],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None, help="目标库名，默认取 settings.DATABASE_URL")
    ap.add_argument("--sql", default=os.path.join(ROOT_DIR, "docs", "schema.sql"))
    args = ap.parse_args()

    base = parse_db_url(settings.DATABASE_URL)
    target = args.db or base["dbname"]

    if not os.path.exists(args.sql):
        print("SQL 文件不存在:", args.sql)
        return 1

    # 1) 建库
    with psycopg.connect(**{**base, "dbname": "postgres"}, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("select 1 from pg_database where datname = %s", (target,))
            if cur.fetchone():
                print(f"库 {target} 已存在，直接使用")
            else:
                cur.execute(f"CREATE DATABASE {target} WITH ENCODING 'UTF8' TEMPLATE template0")
                print(f"库 {target} 已创建")

    # 2) 执行 SQL
    sql = open(args.sql, encoding="utf-8").read()
    try:
        with psycopg.connect(**{**base, "dbname": target}) as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
            conn.commit()
        print("schema.sql 执行完成")
    except psycopg.errors.DuplicateTable as e:
        print("!! 目标库里表已存在，未做任何结构改动：", str(e).splitlines()[0])
        print("   如需重建：先 DROP DATABASE 或删表后再执行。")
        return 2

    # 3) 校验
    with psycopg.connect(**{**base, "dbname": target}) as conn:
        with conn.cursor() as cur:
            cur.execute("select count(*) from pg_tables where schemaname='public'")
            tables = cur.fetchone()[0]
            cur.execute("select count(*) from information_schema.columns where table_schema='public'")
            cols = cur.fetchone()[0]
            checks = {}
            for t in ("tenants", "roles", "plans", "user_roles"):
                cur.execute(f"select count(*) from {t}")
                checks[t] = cur.fetchone()[0]
    print(f"校验：表 {tables} 张 / 字段 {cols} 个")
    print(f"种子数据：{checks}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
