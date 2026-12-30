import asyncio,sys; sys.path.insert(0,r'E:\Project\ai_drama_saas\backend')
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        b=(await db.execute(text('SELECT balance,total_recharge FROM wallet WHERE user_id=:u'),{'u':35})).fetchone()
        n=(await db.execute(text("SELECT count(*),coalesce(sum(amount),0) FROM wallet_record WHERE user_id=:u AND type='recharge'"),{'u':35})).fetchone()
        o=(await db.execute(text("SELECT status FROM recharge_orders WHERE order_no=:o"),{'o':'IDEME2A9621A9FEF4F23'})).fetchone()
        print('{0}|{1}|{2}|{3}|{4}'.format(b[0],b[1],n[0],n[1],o[0] if o else '?'))
asyncio.run(m())
