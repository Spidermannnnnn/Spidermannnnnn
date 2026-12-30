"""周期任务调度回归（Redis 租约选主 + 卡住任务回收）

覆盖：
1. 多实例只有一个 leader（租约锁生效），两边看到的 holder 一致
2. 卡住的渲染任务被回收成 failed（running 超时 / pending 超时两种口径）
3. leader 挂掉后（删掉租约键）会在下一轮 tick 重新选主
4. 权限：viewer 403、admin 200
5. /tenant_stat 不再 500（原来的 k.decode() 坑）

用法（CWD=backend，8100 与 8101 都在跑）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_scheduler.py `
      --a http://127.0.0.1:8100 --b http://127.0.0.1:8101
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name}   {extra}")
        FAILS.append(name)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="http://127.0.0.1:8100")
    ap.add_argument("--b", default="http://127.0.0.1:8101")
    ap.add_argument("--skip-failover", action="store_true", help="跳过等 40s 的切主验证")
    args = ap.parse_args()

    from sqlalchemy import select, delete

    from src.core.redis_client import get_redis
    from src.core.task_scheduler import LEADER_KEY
    from src.db.database import AsyncSessionLocal
    from src.models.drama_render import DramaRenderTask

    rc = get_redis()
    fake_running = "schedtest-" + uuid.uuid4().hex[:12]
    fake_pending = "schedtest-" + uuid.uuid4().hex[:12]

    async with httpx.AsyncClient(timeout=20) as c:

        async def token(base: str, u: str, p: str) -> str:
            r = await c.post(f"{base}/api/v1/auth/login", data={"username": u, "password": p})
            assert r.status_code == 200, f"{u} 登录失败 {r.status_code}"
            return r.json()["access_token"]

        ta = await token(args.a, "admin", "Admin@2026")
        tv = await token(args.a, "viewer", "Viewer@2026")
        HA = {"Authorization": f"Bearer {ta}"}
        HV = {"Authorization": f"Bearer {tv}"}

        print("== 1. 选主：多实例只有一个 leader ==")

        async def snapshot():
            a = (await c.get(f"{args.a}/api/v1/scheduler/status", headers=HA)).json()
            b = (await c.get(f"{args.b}/api/v1/scheduler/status", headers=HA)).json()
            return a, b

        # 刚重启的实例可能还在等上一任租约过期，这里轮询到稳定态（最多 45s），
        # 断言的是「稳态下只有一个 leader」，而不是某一瞬间的时序。
        sa = sb = None
        for _ in range(45):
            sa, sb = await snapshot()
            if len([x for x in (sa, sb) if x.get("is_leader")]) == 1:
                break
            await asyncio.sleep(1)
        print(f"     8100 {sa['instance']} leader={sa['is_leader']}  alive={sa.get('holder_alive')}"
              f" | 8101 {sb['instance']} leader={sb['is_leader']} | holder={sa.get('holder')}")
        both = [sa, sb]
        leaders = [x for x in both if x.get("is_leader")]
        check("稳态下恰好一个是 leader", len(leaders) == 1, f"{[x['is_leader'] for x in both]}")
        check("两边看到的 holder 一致", sa.get("holder") == sb.get("holder"), f"{sa.get('holder')} vs {sb.get('holder')}")
        check("holder 就是那个 leader 的 instance",
              bool(leaders) and leaders[0]["instance"] == sa.get("holder"),
              f"{leaders[0]['instance'] if leaders else None} vs {sa.get('holder')}")
        check("holder 心跳存在（holder_alive）", sa.get("holder_alive") is True, str(sa.get("holder_alive")))
        leader_base = args.a if (leaders and leaders[0]["instance"] == sa["instance"]) else args.b
        follower_base = args.b if leader_base == args.a else args.a

        print("== 2. 权限 ==")
        r403 = await c.get(f"{args.a}/api/v1/scheduler/status", headers=HV)
        check("viewer 无权限 → 403", r403.status_code == 403, f"{r403.status_code}")
        check("admin 可读", sa.get("tick_seconds") is not None)

        print("== 3. 卡住的渲染任务被回收 ==")
        now = datetime.utcnow()
        async with AsyncSessionLocal() as sess:
            for tid, status, delta in (
                (fake_running, "running", 3 * 3600),   # 超过 RENDER_TASK_RUN_TIMEOUT(2h)
                (fake_pending, "pending", 1 * 3600),   # 超过 RENDER_TASK_QUEUE_TIMEOUT(30min)
            ):
                sess.add(
                    DramaRenderTask(
                        task_id=tid,
                        tenant_id="0",
                        name="调度器回收测试",
                        flow_graph={"nodes": [], "edges": []},
                        status=status,
                        progress=0.0,
                        created_at=now - timedelta(seconds=delta),
                    )
                )
            await sess.commit()

        r = await c.post(f"{leader_base}/api/v1/scheduler/tick?force=true", headers=HA)
        check("leader 手动 tick 200", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
        ran = (r.json() or {}).get("ran", {})
        print(f"     ran={ran}")
        check("回收数量 ≥ 2（两条假任务）", ran.get("reap_stuck_render_tasks", 0) >= 2, str(ran))

        async with AsyncSessionLocal() as sess:
            rows = (
                await sess.execute(
                    select(DramaRenderTask).where(DramaRenderTask.task_id.in_([fake_running, fake_pending]))
                )
            ).scalars().all()
            got = {x.task_id: x for x in rows}
            ok_status = all(x.status == "failed" for x in got.values()) and len(got) == 2
            check("两条任务都变 failed", ok_status, str({k: v.status for k, v in got.items()}))
            check("running 的失败原因是执行超时",
                  "执行超时" in (got[fake_running].error_msg or ""), got[fake_running].error_msg)
            check("pending 的失败原因是排队超时",
                  "排队超时" in (got[fake_pending].error_msg or ""), got[fake_pending].error_msg)
            check("finished_at 已写", all(x.finished_at is not None for x in got.values()))

        print("== 4. 非 leader 不执行（force=false）==")
        rf = await c.post(f"{follower_base}/api/v1/scheduler/tick?force=false", headers=HA)
        body = rf.json() if rf.status_code == 200 else {}
        check("非 leader 直接拒绝执行", body.get("leader") is False and not body.get("ran"),
              f"{rf.status_code} {str(body)[:120]}")

        print("== 5. /tenant_stat 不再 500 ==")
        probe_key = "tenant:task:9999"
        await rc.set(probe_key, 3, ex=60)
        rs = await c.get(f"{args.a}/api/v1/scheduler/tenant_stat", headers=HA)
        check("tenant_stat 200", rs.status_code == 200, f"{rs.status_code} {rs.text[:120]}")
        check("能读出计数", (rs.json() or {}).get(probe_key) == 3, str(rs.json())[:120])
        await rc.delete(probe_key)

        if not args.skip_failover:
            print("== 6. 死锁占位（锁在但无心跳）→ 心跳检测清锁接管（最多等 40s）==")
            # 模拟「上一个 leader 被 kill -9，锁还挂着 600s，但心跳早没了」
            from src.core.task_scheduler import HB_KEY

            await rc.set(LEADER_KEY, "STALE-TEST", ex=600)
            await rc.delete(HB_KEY)
            got = None
            for _ in range(40):
                sa2, sb2 = await snapshot()
                if sa2.get("holder") != "STALE-TEST" and len(
                    [x for x in (sa2, sb2) if x.get("is_leader")]
                ) == 1:
                    got = (sa2, sb2)
                    break
                await asyncio.sleep(1)
            if got:
                sa2, sb2 = got
                print(f"     接管后 8100={sa2['is_leader']} 8101={sb2['is_leader']} holder={sa2.get('holder')}")
                check("死锁被心跳检测清掉并有新 leader", True)
                check("新 leader 心跳恢复", sa2.get("holder_alive") is True, str(sa2.get("holder_alive")))
            else:
                check("死锁被心跳检测清掉并有新 leader", False, f"40s 内未接管 holder={sa2.get('holder')}")

        async with AsyncSessionLocal() as sess:
            await sess.execute(delete(DramaRenderTask).where(DramaRenderTask.task_id.in_([fake_running, fake_pending])))
            await sess.commit()
        print("     已清理两条假任务")

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
