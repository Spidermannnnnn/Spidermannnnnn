"""
性能索引迁移（幂等）。

解决的问题：
1. `/drama/list` 走 `status` 过滤 + `sort desc, id desc` 排序 + offset 分页，
   只有单列 `ix_drama_status` 时数据库要额外排序，翻页越深越慢。
   → 复合索引 (status, sort DESC, id DESC)，排序与分页都走索引。
2. 「我是否已解锁该剧」按 (user_id, drama_id) 查，原先是两个单列索引，
   PG 只会用一个，另一个条件退化为过滤后回表。
3. 弹幕按直播间倒序拉最近 N 条，(stream_id, id) 复合索引可以只扫索引。
4. 大量 `ix_<table>_id` 是 SQLAlchemy 在 `Column(primary_key=True, index=True)` 上
   生成的，和主键索引完全重复：只增加写放大和缓存占用，没有任何收益。

用法（CWD=backend）：
  & ..\\.venv\\Scripts\\python.exe scripts\\migrate_perf_index.py            # 只建索引
  ... --drop-redundant                                                    # 顺带删重复 id 索引
  ... --show                                                              # 只看现状不改

生产大表注意：CREATE INDEX 会锁写（普通索引非 CONCURRENTLY）。
百亿行级别的表请手工改用 `CREATE INDEX CONCURRENTLY`，或先建后切换。
"""
import argparse
import asyncio

import asyncpg

DSN = dict(host="127.0.0.1", port=5434, user="postgres", password="root", database="dh_saas")

# (索引名, 建索引 SQL)
NEW_INDEXES = [
    (
        "ix_drama_status_sort_id",
        "CREATE INDEX IF NOT EXISTS ix_drama_status_sort_id ON drama (status, sort DESC, id DESC)",
    ),
    (
        "ix_drama_purchase_user_drama",
        "CREATE INDEX IF NOT EXISTS ix_drama_purchase_user_drama ON drama_purchase (user_id, drama_id)",
    ),
    (
        "ix_danmaku_stream_id_id",
        "CREATE INDEX IF NOT EXISTS ix_danmaku_stream_id_id ON danmaku (stream_id, id DESC)",
    ),
    (
        "ix_wallet_user_id",
        "CREATE INDEX IF NOT EXISTS ix_wallet_user_id ON wallet (user_id)",
    ),
    (
        "ix_wallet_record_user_created",
        "CREATE INDEX IF NOT EXISTS ix_wallet_record_user_created ON wallet_record (user_id, created_at DESC)",
    ),
]


async def show(conn):
    rows = await conn.fetch(
        """
        select tablename, indexname, indexdef
        from pg_indexes where schemaname='public'
        order by tablename, indexname
        """
    )
    for r in rows:
        d = r["indexdef"]
        print(f'{r["tablename"]:22s} {r["indexname"]:36s} {d[d.find("("):]}')
    print(f"共 {len(rows)} 个索引")


async def find_redundant(conn) -> list[tuple[str, str]]:
    """找出「单列 id 索引」且同表已有主键索引（主键必然含 id）的重复索引。"""
    rows = await conn.fetch(
        """
        select i.tablename, i.indexname
        from pg_indexes i
        join (
            select tablename from pg_indexes where indexname like '%_pkey'
        ) p on p.tablename = i.tablename
        where i.schemaname = 'public'
          and i.indexname not like '%_pkey'
          and i.indexdef ~ '\\(id\\)$'
        order by i.tablename, i.indexname
        """
    )
    return [(r["tablename"], r["indexname"]) for r in rows]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drop-redundant", action="store_true", help="删除与主键重复的单列 id 索引")
    ap.add_argument("--show", action="store_true", help="只打印现状")
    ap.add_argument("--dsn", default="", help="覆盖默认 DSN，形如 postgresql://user:pass@host:port/db")
    args = ap.parse_args()

    dsn = args.dsn.replace("postgresql+asyncpg://", "postgresql://") if args.dsn else ""
    conn = await (asyncpg.connect(dsn) if dsn else asyncpg.connect(**DSN))

    if args.show:
        await show(conn)
        await conn.close()
        return

    for name, sql in NEW_INDEXES:
        try:
            await conn.execute(sql)
            print(f"[ok]   {name}")
        except asyncpg.PostgresError as e:
            # 表/列不存在（例如 wallet_record 在某些部署里没建）不阻塞其它索引
            print(f"[skip] {name}  {type(e).__name__}: {str(e).splitlines()[0]}")

    redundant = await find_redundant(conn)
    if not redundant:
        print("没有与主键重复的单列 id 索引")
    else:
        print(f"\n与主键重复的索引 {len(redundant)} 个：")
        for t, i in redundant:
            print(f"  {t}.{i}")
        if args.drop_redundant:
            for t, i in redundant:
                try:
                    await conn.execute(f'DROP INDEX IF EXISTS "{i}"')
                    print(f"[drop] {t}.{i}")
                except asyncpg.PostgresError as e:
                    print(f"[keep] {t}.{i}  {e}")
        else:
            print("（加 --drop-redundant 才会删除；删主键重复索引是安全的，只影响无用的写放大）")

    print()
    await show(conn)
    await conn.close()


asyncio.run(main())
