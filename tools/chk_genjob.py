import asyncio, sys, json
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as s:
        cols = (await s.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='gen_job' ORDER BY ordinal_position"
        ))).fetchall()
        print("  gen_job 列:", ", ".join(c[0] for c in cols))
        print("")
        rows = (await s.execute(text(
            "SELECT * FROM gen_job WHERE CAST(id AS text) LIKE '%0a994fe469%'"
        ))).fetchall()
        for r in rows:
            d = r._mapping
            for k, v in d.items():
                print("   %-16s %s" % (k, str(v)[:300]))
        print("")
        print("  === 对照：最后 3 条 gen_job 的状态与 payload 键 ===")
        rs = (await s.execute(text(
            "SELECT * FROM gen_job ORDER BY created_at DESC LIMIT 3"
        ))).fetchall()
        for r in rs:
            d = r._mapping
            pl = d.get('payload') or {}
            if isinstance(pl, str):
                try: pl = json.loads(pl)
                except Exception: pl = {'<raw>': pl[:200]}
            print("   id=%s status=%s stage=%s err=%s" % (
                str(d.get('id'))[:14], d.get('status'),
                d.get('stage') or d.get('progress'), str(d.get('err') or d.get('error'))[:90]))
            print("     payload键=%s" % sorted(pl.keys()) if isinstance(pl, dict) else "     payload非dict")
            print("     tenant_id=%r billing_task_id=%r" % (
                pl.get('tenant_id') if isinstance(pl, dict) else None,
                pl.get('billing_task_id') if isinstance(pl, dict) else None))
asyncio.run(m())