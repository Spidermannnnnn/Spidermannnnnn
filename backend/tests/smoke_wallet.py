"""钱包账本冒烟测试 — 只读为主, 零副作用, 可反复跑。

用法:
    python tests/smoke_wallet.py                     # 读 .env 的 DATABASE_URL
    DATABASE_URL=postgresql://... python tests/smoke_wallet.py
    python tests/smoke_wallet.py --write             # 额外做真实 INSERT 往返(会清理)

退出码: 全过=0, 有FAIL=1 (可直接接 CI / 上线门禁)
"""
import asyncio
import os
import sys

try:
    import asyncpg
except ImportError:
    print("需要 asyncpg: pip install asyncpg")
    sys.exit(2)

APP_ROLE = os.getenv("APP_ROLE", "drama_app")
WRITE = "--write" in sys.argv


def _load_env():
    """尽量读 .env 的 DATABASE_URL(不依赖额外包)."""
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    for p in (".env", "backend/.env", "../.env"):
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("DATABASE_URL"):
                        return line.split("=", 1)[1].strip().strip("\"'")
        except FileNotFoundError:
            continue
    return ""


PASS, FAIL, WARN = "PASS", "FAIL", "WARN"
results = []


def rec(name, status, detail=""):
    results.append((name, status, detail))
    icon = {PASS: "✅", FAIL: "❌", WARN: "⚠️"}.get(status, "?")
    print(f"  {icon} [{status}] {name}" + (f" — {detail}" if detail else ""))


async def main():
    dsn = _load_env()
    if not dsn:
        print("找不到 DATABASE_URL (设环境变量或 .env)")
        return 1
    # asyncpg 需要 postgresql:// (sqlalchemy 的 +asyncpg 要去掉)
    dsn = dsn.replace("+asyncpg", "").replace("+psycopg", "")
    print(f"连接: {dsn.split('@')[-1] if '@' in dsn else dsn}\n")

    conn = await asyncpg.connect(dsn)
    try:
        print("① 开关状态")
        v = await conn.fetchval("SELECT v FROM wallet_flags WHERE k='allow_direct'")
        if v is False:
            rec("allow_direct 开关=关闭", PASS)
        else:
            rec("allow_direct 开关", FAIL, f"当前={v} (应为 f, 敞开会允许直改余额)")

        print("\n② 触发器存在")
        tg = await conn.fetchval(
            "SELECT tgname FROM pg_trigger WHERE tgrelid='wallet'::regclass AND NOT tgisinternal LIMIT 1"
        )
        if tg:
            rec("wallet 直改防护触发器存在", PASS, tg)
        else:
            rec("wallet 直改防护触发器", FAIL, "未找到 (迁移没跑?)")

        print("\n③ 直改被拦(事务内试改后回滚)")
        async with conn.transaction():
            try:
                await conn.execute("UPDATE wallet SET balance=balance WHERE id=1")
                rec("直改 balance 应被拦", FAIL, "居然成功了 — 触发器没生效!")
            except asyncpg.exceptions.RaiseError:
                rec("直改 balance 被拦", PASS)
            except Exception as e:
                rec("直改 balance", WARN, f"{type(e).__name__}: {e}")
            raise _Rollback  # 强制回滚, 不污染

    except _Rollback:
        pass

    # 上面事务回滚后继续
    try:
        print("\n④ 白名单放行(表驱动, 事务内改表后回滚)")
        old = await conn.fetchval("SELECT v FROM wallet_flags WHERE k='allow_direct'")
        async with conn.transaction():
            await conn.execute("UPDATE wallet_flags SET v=true WHERE k='allow_direct'")
            try:
                await conn.execute("UPDATE wallet SET balance=balance WHERE id=1")
                rec("表驱动白名单放行直改", PASS)
            except Exception as e:
                rec("表驱动白名单放行", FAIL, f"仍被拦: {e}")
            raise _Rollback
        new = await conn.fetchval("SELECT v FROM wallet_flags WHERE k='allow_direct'")
        if old == new:
            rec("全局表开关未被污染", PASS, f"仍为 {new}")
        else:
            rec("全局表开关被改动", FAIL, f"{old} -> {new}")
    except _Rollback:
        pass

    try:
        print("\n⑤ 流水表权限(应用角色不可改)")
        rows = await conn.fetch(
            "SELECT privilege_type FROM information_schema.role_table_grants "
            "WHERE table_schema='public' AND table_name='wallet_record' AND grantee=$1",
            APP_ROLE,
        )
        privs = {r["privilege_type"] for r in rows}
        bad = {"UPDATE", "DELETE", "TRUNCATE"} & privs
        if not bad:
            rec("应用角色无 UPDATE/DELETE/TRUNCATE", PASS, f"现有={sorted(privs)}")
        else:
            rec("应用角色仍可改流水", FAIL, f"多余权限={sorted(bad)}")

        print("\n⑥ 流水表可追加(正常入账不受影响)")
        need = {"INSERT", "SELECT"} & privs
        if len(need) == 2:
            rec("应用角色有 SELECT+INSERT", PASS)
        else:
            rec("应用角色缺 SELECT/INSERT", FAIL, f"现有={sorted(privs)}")

        print("\n⑦ 余额链自洽(balance_after 逐条递推)")
        rows = await conn.fetch(
            "SELECT id, type, amount, balance_after FROM wallet_record "
            "WHERE wallet_id=1 ORDER BY id"
        )
        if not rows:
            rec("wallet_id=1 流水", WARN, "无流水, 跳过链校验")
        else:
            run, broken = None, []
            for r in rows:
                amt = float(r["amount"] or 0)
                ba = float(r["balance_after"] or 0)
                t = (r["type"] or "").lower()
                if run is None:
                    run = ba
                else:
                    expect = run + amt if ("recharge" in t or "in" in t) else run - amt
                    if abs(expect - ba) > 0.02:
                        broken.append(f"id={r['id']} {t} 期望{expect:.2f}≠实际{ba:.2f}")
                    run = ba
            if not broken:
                rec(f"余额链自洽({len(rows)}条)", PASS, f"链尾={run:.2f}")
            else:
                rec("余额链断裂", FAIL, "; ".join(broken[:3]))

        print("\n⑧ 链尾 = 快照余额")
        snap = await conn.fetchval("SELECT balance FROM wallet WHERE id=1")
        if rows and snap is not None:
            if abs(float(snap) - float(rows[-1]["balance_after"])) <= 0.02:
                rec("链尾=快照", PASS, f"{float(snap):.2f}")
            else:
                rec("链尾≠快照", FAIL,
                    f"快照{float(snap):.2f} vs 链尾{float(rows[-1]['balance_after']):.2f}")
        else:
            rec("快照对账", WARN, f"snap={snap}")

        print("\n⑨ 累计字段 total_recharge = Σ充值")
        s = await conn.fetchval(
            "SELECT sum(amount) FROM wallet_record WHERE wallet_id=1 AND type LIKE '%recharge%'"
        )
        tot = await conn.fetchval(
            "SELECT total_recharge FROM wallet WHERE id=1"
        )
        if s is not None and tot is not None and abs(float(s) - float(tot)) <= 0.02:
            rec("total_recharge 一致", PASS, f"{float(tot):.2f}")
        elif tot is None:
            rec("total_recharge", WARN, "字段为 NULL")
        else:
            rec("total_recharge 不一致", FAIL, f"Σ充值{float(s):.2f} vs 字段{float(tot):.2f}")

        if WRITE:
            print("\n⑩ 真实 INSERT 往返(写后清理)")
            async with conn.transaction():
                r = await conn.fetchrow(
                    "INSERT INTO wallet_record (wallet_id,amount,balance_after,type) "
                    "VALUES (1, 0.01, 0.01, 'recharge') RETURNING id"
                )
                await conn.execute("DELETE FROM wallet_record WHERE id=$1", r["id"])
                raise _Rollback
            rec("INSERT 往返", PASS, "已回滚")

    except _Rollback:
        pass
    except Exception as e:
        rec("测试异常", FAIL, f"{type(e).__name__}: {e}")

    await conn.close()

    print("\n" + "=" * 46)
    p = sum(1 for _, s, _ in results if s == PASS)
    f = sum(1 for _, s, _ in results if s == FAIL)
    w = sum(1 for _, s, _ in results if s == WARN)
    print(f"  通过 {p}  失败 {f}  警告 {w}")
    if f:
        print("  ❌ 有 FAIL — 勿上线, 先看上面具体项")
        for n, s, d in results:
            if s == FAIL:
                print(f"     · {n}: {d}")
    else:
        print("  ✅ 全绿 — 账务链路可上线")
    print("=" * 46)
    return 1 if f else 0


class _Rollback(Exception):
    """事务内强制回滚用(不算失败)."""


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
