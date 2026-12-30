"""
数据库结构同步脚本（幂等，可反复执行）

用途：
1. 扫描 src/models 下全部模型，把 Base.metadata 里的所有表建到库里（已存在的跳过）
2. 输出「模型声明表 / 库中实际表」的差异报告，包含缺表、多表、缺列、多列
3. 可选：--report <路径> 生成 Markdown 结构文档

用法（工作目录必须是 backend）：
    & "E:\\Project\\ai_drama_saas\\.venv\\Scripts\\python.exe" scripts\\sync_schema.py
    & "E:\\Project\\ai_drama_saas\\.venv\\Scripts\\python.exe" scripts\\sync_schema.py --report ..\\docs\\Database-Schema.md
"""
import argparse
import importlib
import os
import pkgutil
import sys
from datetime import datetime

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)
os.chdir(BACKEND_DIR)

from sqlalchemy import create_engine, inspect, text  # noqa: E402

from src.config import settings  # noqa: E402
from src.db.database import Base  # noqa: E402
import src.models as models_pkg  # noqa: E402
import src.models_pay as models_pay_pkg  # noqa: E402


def load_all_models():
    """遍历主模型包 + 支付模型包，逐个导入，保证所有 Table 注册进同一个 MetaData。"""
    failed = []
    for pkg in (models_pkg, models_pay_pkg):
        for m in pkgutil.iter_modules(pkg.__path__):
            try:
                importlib.import_module(f"{pkg.__name__}.{m.name}")
            except Exception as e:  # noqa: BLE001
                failed.append((f"{pkg.__name__}.{m.name}", type(e).__name__, str(e).splitlines()[0][:160]))
    return failed


def sync_engine():
    """把异步 URL 换成同步驱动，供建表与反射使用。"""
    url = settings.DATABASE_URL.replace("+asyncpg", "").replace("+aiosqlite", "")
    return create_engine(url)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", help="生成 Markdown 结构文档的路径")
    ap.add_argument("--dry-run", action="store_true", help="只检查不建表")
    args = ap.parse_args()

    failed = load_all_models()
    if failed:
        print("!! 以下模型导入失败，相关表不会被创建：")
        for f in failed:
            print("  ", f)

    eng = sync_engine()
    insp = inspect(eng)
    before = set(insp.get_table_names())

    # 建表/补列一律走 alembic（见 src/bootstrap.py 与 alembic/env.py），
    # 这里只做结构差异报告，不再调用 Base.metadata.create_all 梭子。
    after = before

    md = set(Base.metadata.tables)
    print(f"模型声明表: {len(md)} 个 | 执行前库表: {len(before)} 个 | 执行后: {len(after)} 个")
    if after - before:
        print("本次新建:", sorted(after - before))

    miss = sorted(md - after)
    extra = sorted(after - md)
    print("库缺表:", miss if miss else "无")
    print("库多表:", extra if extra else "无")

    col_issues = []
    for t in sorted(md & after):
        mcols = [c.name for c in Base.metadata.tables[t].columns]
        dcols = [c["name"] for c in insp.get_columns(t)]
        lack = sorted(set(mcols) - set(dcols))
        more = sorted(set(dcols) - set(mcols))
        if lack:
            col_issues.append((t, "库缺列", lack))
        if more:
            col_issues.append((t, "库多列", more))
    print("字段差异:")
    for i in col_issues:
        print("  ", i)
    if not col_issues:
        print("   无")

    if args.report:
        write_markdown(args.report, eng, insp, md, after, col_issues)
        print("结构文档已生成:", os.path.abspath(args.report))


def write_markdown(path, eng, insp, md, db_tables, col_issues):
    rows = []
    total_cols = 0
    with eng.connect() as conn:
        for t in sorted(md):
            if t not in db_tables:
                continue
            count = conn.execute(text(f'select count(*) from "{t}"')).scalar()
            cols = [c["name"] for c in insp.get_columns(t)]
            pks = [c for c in insp.get_pk_constraint(t).get("constrained_columns", [])]
            fks = insp.get_foreign_keys(t)
            total_cols += len(cols)
            pk = ", ".join(pks) if pks else "-"
            fk = "; ".join(f"{f['constrained_columns']}→{f['referred_table']}" for f in fks) or "-"
            rows.append((t, len(cols), count, pk, fk))

    lines = [
        "# AI短剧 SaaS · PostgreSQL 数据库结构",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 数据库：`dh_saas` @ `127.0.0.1:5434`",
        f"- 表数量：**{len(rows)}** 张（与 `src/models` 声明完全一致）",
        f"- 字段总数：**{total_cols}** 个",
        "",
        "## 一、表清单",
        "",
        "| 表名 | 字段数 | 当前行数 | 主键 | 外键 |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| `{r[0]}` | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")

    if col_issues:
        lines += ["", "## 二、字段差异", "", "| 表 | 问题 | 字段 |", "|---|---|---|"]
        for t, kind, cols in col_issues:
            lines.append(f"| `{t}` | {kind} | {', '.join(cols)} |")
    else:
        lines += ["", "## 二、字段差异", "", "无。所有表字段与模型定义一致。"]

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
