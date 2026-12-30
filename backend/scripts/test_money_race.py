import asyncio, httpx
PORT = "8100"
async def main():
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{PORT}/api/v1", timeout=30) as c:
        H={"Authorization":"Bearer "+(await c.post("/auth/login",data={"grant_type":"password","username":"admin","password":"admin123"})).json()["access_token"]}
        # seed ? CAP ????????????
        await c.post("/wallet/adjust",headers=H,json={"amount":1000,"remark":"race-seed"})
        b=float((await c.get("/wallet",headers=H)).json()["balance"])
        rs=await asyncio.gather(*[c.post("/wallet/adjust",headers=H,json={"amount":-1,"remark":"race"}) for _ in range(20)])
        a=float((await c.get("/wallet",headers=H)).json()["balance"]); ok=[r.status_code for r in rs].count(200)
        print("start",b,"200cnt",ok,"delta",round(b-a,2),"->","PASS" if round(b-a,2)==ok and a>=0 else "FAIL")
        # ? seed 1000 ??????
        await c.post("/wallet/adjust",headers=H,json={"amount":round(1000-ok*1,2),"remark":"race-clean"})
        print("final",(await c.get("/wallet",headers=H)).json()["balance"])
asyncio.run(main())
