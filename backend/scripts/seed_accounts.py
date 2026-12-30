# -*- coding: utf-8 -*-
"""
账号初始化 / 密码维护脚本（幂等，可反复执行）

用法:
  python scripts/seed_accounts.py                 # 建号 + 自检（不覆盖已有密码）
  python scripts/seed_accounts.py --reset-password # 强制重置为下方 DEFAULT_PASSWORD
  python scripts/seed_accounts.py --password 'Xxx@123'  # 指定密码
"""
import sys, asyncio, argparse
sys.path.insert(0, ".")

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from src.db.database import AsyncSessionLocal
from src.core.security import get_password_hash, verify_password

DEFAULT_PASSWORD = "Admin@123456"

# 目标账号：username 唯一键
ACCOUNTS = [
    {"username": "admin",  "tenant_id": 1, "is_superuser": True,
     "nickname": "超级管理员", "role": "超级管理员"},
    {"username": "viewer", "tenant_id": 2, "is_superuser": False,
     "nickname": "普通用户",   "role": "普通用户"},
]


async def ensure_tenant(sess, tid: int):
    """租户兜底：tenant_id 没有对应行会引发后续所有按租户查询的诡异问题。"""
    row = await sess.execute(text("select id from tenants where id=:id"), {"id": tid})
    if row.first():
        return
    await sess.execute(text(
        "insert into tenants (id, name, is_active, created_at) "
        "values (:id, :name, true, now())"),
        {"id": tid, "name": "租户%d" % tid})
    print("   + 补建 tenants id=%d" % tid)


async def ensure_role(sess, name: str, tid: int):
    """取角色 id；没有就建一个全局角色。"""
    r = await sess.execute(text(
        "select id from roles where name=:n order by coalesce(is_global,false) desc, id limit 1"),
        {"n": name})
    hit = r.first()
    if hit:
        return hit[0]
    r2 = await sess.execute(text(
        "insert into roles (name, tenant_id, is_global, permissions) "
        "values (:n, :tid, true, '[]'::json) returning id"),
        {"n": name, "tid": tid})
    rid = r2.scalar_one()
    print("   + 补建 roles '%s' id=%s" % (name, rid))
    return rid


async def ensure_wallet(sess, uid: int, tid: int):
    """钱包必须与 user 同 tenant_id，否则 tenant_of() 取到 0，余额全丢。"""
    r = await sess.execute(text("select id, tenant_id from wallet where user_id=:u"), {"u": uid})
    hit = r.first()
    if hit:
        if hit[1] != tid:
            await sess.execute(text("update wallet set tenant_id=:t where id=:id"),
                               {"t": tid, "id": hit[0]})
            print("   ! 钱包 tenant_id 修正 %s -> %s" % (hit[1], tid))
        return hit[0]
    r2 = await sess.execute(text(
        "insert into wallet (tenant_id, user_id, balance, frozen, "
        "total_recharge, total_consume, created_at, updated_at) "
        "values (:t, :u, 0, 0, 0, 0, now(), now()) returning id"),
        {"t": tid, "u": uid})
    wid = r2.scalar_one()
    print("   + 补建 wallet id=%s (tenant=%s)" % (wid, tid))
    return wid


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset-password", action="store_true")
    ap.add_argument("--password", default=None)
    args = ap.parse_args()
    pwd = args.password or DEFAULT_PASSWORD

    async with AsyncSessionLocal() as sess:
        for acc in ACCOUNTS:
            uname, tid = acc["username"], acc["tenant_id"]
            print("\n== %s (tenant=%s)" % (uname, tid))

            await ensure_tenant(sess, tid)

            r = await sess.execute(text("select id, password_hash from users where username=:u"),
                                   {"u": uname})
            hit = r.first()
            if hit:
                uid = hit[0]
                if args.reset_password or args.password:
                    await sess.execute(text("update users set password_hash=:h where id=:id"),
                                       {"h": get_password_hash(pwd), "id": uid})
                    print("   ~ 密码已重置")
                else:
                    print("   = 已存在 id=%s，密码保留" % uid)
            else:
                r2 = await sess.execute(text(
                    "insert into users (username, password_hash, nickname, is_superuser, "
                    "is_active, tenant_id, created_at) "
                    "values (:u, :h, :n, :su, true, :t, now()) returning id"),
                    {"u": uname, "h": get_password_hash(pwd),
                     "n": acc["nickname"], "su": acc["is_superuser"], "t": tid})
                uid = r2.scalar_one()
                print("   + 建号 id=%s" % uid)

            rid = await ensure_role(sess, acc["role"], tid)
            r3 = await sess.execute(text(
                "select 1 from user_roles where user_id=:u and role_id=:r"),
                {"u": uid, "r": rid})
            if not r3.first():
                await sess.execute(text(
                    "insert into user_roles (user_id, role_id) values (:u, :r)"),
                    {"u": uid, "r": rid})
                print("   + 绑定角色 %s" % acc["role"])

            await ensure_wallet(sess, uid, tid)

        await sess.commit()

        # ---- 自检：回读 + 校验哈希 + 一致性 ----
        print("\n" + "=" * 56)
        print("自检")
        print("=" * 56)
        ok_all = True
        for acc in ACCOUNTS:
            r = await sess.execute(text(
                "select u.id, u.username, u.password_hash, u.tenant_id, u.is_superuser, "
                "w.id as wid, w.tenant_id as wtid, w.balance "
                "from users u left join wallet w on w.user_id=u.id "
                "where u.username=:u"), {"u": acc["username"]})
            row = r.mappings().first()
            if not row:
                print("❌ %s 不存在" % acc["username"]); ok_all = False; continue
            good = verify_password(pwd, row["password_hash"] or "")
            same = row["tenant_id"] == row["wtid"]
            flag = "✅" if (good and same and row["wid"]) else "❌"
            if not (good and same and row["wid"]):
                ok_all = False
            print("%s %-7s uid=%s wid=%s tenant=%s/%s 余额=%s 校验=%s" % (
                flag, row["username"], row["id"], row["wid"],
                row["tenant_id"], row["wtid"], row["balance"], good))

        print("\n密码: %s" % pwd)
        print("登录: curl -s -X POST http://127.0.0.1:8102/api/v1/auth/login "
              "-H 'Content-Type: application/x-www-form-urlencoded' "
              "-d 'username=admin&password=%s'" % pwd)
        print("\n%s" % ("✅ 全部通过" if ok_all else "❌ 有项没过，看上面"))

asyncio.run(main())
