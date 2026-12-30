import asyncio
from src.core.database import AsyncSessionLocal
from src.models.permission import Permission

async def run():
    perms = [
        ("material:read", "查看素材"),
        ("material:upload", "上传素材"),
        ("material:delete", "删除素材"),
        ("script:read", "读取剧本"),
        ("script:write", "增改删剧本"),
        ("render:submit", "提交渲染任务"),
        ("render:read", "查看渲染记录"),
    ]
    async with AsyncSessionLocal() as db:
        for code, name in perms:
            exist = await db.execute(Permission.__table__.select().where(Permission.code == code))
            if not exist.scalar_one_or_none():
                db.add(Permission(code=code, name=name))
        await db.commit()
        print("✅ 业务权限初始化完成")

if __name__ == "__main__":
    asyncio.run(run())