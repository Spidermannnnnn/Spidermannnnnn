import asyncio, sys
sys.path.insert(0, ".")
from src.db.database import AsyncSessionLocal
from sqlalchemy import text


async def m():
    async with AsyncSessionLocal() as s:
        # 1. admin 自己扣自己的那 -1.00（user_id 列全是 1，不是跨户）
        r = await s.execute(text(
            "delete from wallet_record where amount=-1.00 and remark is null and type='admin_adjust'"))
        print("  假跨户-1 清了", r.rowcount, "行")

        # 2. 刚才那两发 type_probe（8100 一发 + 8080 一发，各 0.01）
        r = await s.execute(text("delete from wallet_record where remark in ('probe','type_probe')"))
        print("  probe 清了", r.rowcount, "行")

        # 3. 碑上那个数，原路拨回
        await s.execute(text("update wallet set balance='99788.10' where tenant_id=0 and user_id=1"))
        await s.execute(text("update wallet set balance='1.20'    where tenant_id=0 and user_id=2"))
        await s.commit()

        print("  🪦 归位:", [tuple(x) for x in (await s.execute(
            text("select tenant_id,user_id,balance from wallet order by user_id"))).all()])
        print("  幽灵999 :", [tuple(x) for x in (await s.execute(
            text("select count(*) from wallet where tenant_id=999"))).all()], "<- 该 0")
        print("  假跨户-1剩余:", [tuple(x) for x in (await s.execute(
            text("select count(*) from wallet_record where amount=-1.00 and remark is null"))).all()], "<- 该 0")
        print("  最近5条 :")
        for x in (await s.execute(text(
                "select id,user_id,amount,remark,type from wallet_record order by id desc limit 5"))).all():
            print("    ", tuple(x))


asyncio.run(m())
