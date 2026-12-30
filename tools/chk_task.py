import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

TID = "0a994fe469f446f2811635017e4f90e1"

async def m():
    async with AsyncSessionLocal() as s:
        cols = (await s.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name='task' ORDER BY ordinal_position"
        ))).fetchall()
        print("  task 表列:", ", ".join(c[0] for c in cols))
        print("")
        where = " OR ".join([
            "CAST(id AS text) LIKE '%s%%'" % TID[:8],
            "CAST(task_id AS text) LIKE '%s%%'" % TID[:8],
        ]) if False else None
        # 逐列找像 id 的列，拼出可用 WHERE
        idcols = [c[0] for c in cols if c[0] in ('id','task_id','uid','uuid')]
        txtcols = [c[0] for c in cols if c[1] in ('json','jsonb','text','character varying')]
        cond = " OR ".join(["CAST(%s AS text) LIKE :p" % c for c in idcols + txtcols])
        sql = "SELECT * FROM task WHERE " + cond + " ORDER BY 1 DESC LIMIT 3"
        rows = (await s.execute(text(sql), {"p": "%" + TID + "%"})).fetchall()
        if not rows:
            print("   按 task_id 全列扫也没命中，改打最近 3 条")
            rows = (await s.execute(text("SELECT * FROM task ORDER BY id DESC LIMIT 3"))).fetchall()
        for r in rows:
            d = r._mapping
            print("  ---")
            for k, v in d.items():
                print("   %-16s %s" % (k, str(v)[:200]))
asyncio.run(m())