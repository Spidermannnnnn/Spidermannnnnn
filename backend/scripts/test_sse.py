"""SSE 实时推送回归：/task/stream/{task_id} 与 /sse/tenant/{tenant_id}。

这两个端点此前在后端根本不存在（前端 EventSource 一直 404），本轮补上后必须验证：
1. 连上立刻收到当前任务快照（不是干等）；
2. 别的进程（Celery worker）publish 到总线时，SSE 能收到 —— 这是跨进程的核心；
3. 任务终态（failed/success）后流自动结束，不挂住连接；
4. 租户流连上先补历史，之后能收到新事件；
5. 不存在的 task_id 立即返回 not_found 并关闭。

脚本自建一条假任务、结束自删，不影响任何真实数据。
"""
from __future__ import annotations

import asyncio
import json
import sys
import uuid
from pathlib import Path

import httpx
import redis as sync_redis

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from src.db.database import AsyncSessionLocal  # noqa: E402
from src.models.drama_render import DramaRenderTask  # noqa: E402

BASE = "http://127.0.0.1:8100"
REDIS_URL = "redis://:Redis%40Pass@127.0.0.1:6379/0"
TENANT = "1"
PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def r():
    return sync_redis.from_url(REDIS_URL, decode_responses=True)


async def _read_events(url: str, max_events: int, timeout: float = 20.0) -> list[dict]:
    """读 SSE 流直到 max_events 条 data 或超时/结束。"""
    events: list[dict] = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout)) as client:
        async with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                return [{"_status": resp.status_code}]
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                try:
                    events.append(json.loads(line[5:].strip()))
                except Exception:
                    events.append({"_raw": line})
                if len(events) >= max_events:
                    break
    return events


async def main() -> int:
    task_id = "sse-" + uuid.uuid4().hex[:16]
    async with AsyncSessionLocal() as s:
        s.add(DramaRenderTask(task_id=task_id, tenant_id=TENANT, name="SSE 测试任务",
                              flow_graph={"nodes": [], "edges": []}, status="pending", progress=0.0))
        await s.commit()

    try:
        print("\n[1] /task/stream：连上立刻收到快照")
        snap = await _read_events(f"{BASE}/task/stream/{task_id}", 1)
        ok = bool(snap) and snap[0].get("task_id") == task_id and snap[0].get("status") == "pending"
        check("收到初始快照且 status=pending", ok, str(snap[:1]))

        print("\n[2] 跨进程总线推送：另起 publish，SSE 能收到")
        pub = r()

        async def reader():
            return await _read_events(f"{BASE}/task/stream/{task_id}", 2)

        # 先连上（订阅登记进进程），再 publish —— 顺序反了订阅者还没登记，事件会丢
        rt = asyncio.create_task(reader())
        await asyncio.sleep(1.0)
        pub.publish("bus:task", json.dumps({"task_id": task_id, "tenant_id": TENANT, "status": "running",
                                            "progress": 55.0, "done": False}))
        ev = await rt
        check("收到 progress=55 的运行事件",
              len(ev) >= 2 and any(e.get("progress") == 55.0 for e in ev), str(ev))

        print("\n[3] 终态自动收口：任务置 failed 后流应结束")
        async with AsyncSessionLocal() as s:
            t = (await s.execute(select(DramaRenderTask).where(DramaRenderTask.task_id == task_id))).scalars().first()
            t.status = "failed"
            t.error_msg = "SSE 测试"
            await s.commit()
        pub.publish("bus:task", json.dumps({"task_id": task_id, "tenant_id": TENANT, "status": "failed",
                                            "progress": 55.0, "done": True, "error_msg": "SSE 测试"}))
        ev2 = await asyncio.wait_for(_read_events(f"{BASE}/task/stream/{task_id}", 2), timeout=25)
        check("收到 terminal 事件", any(e.get("status") in ("failed", "success") for e in ev2), str(ev2))
        # 再连一次：因为是终态，只应收到一条快照就结束
        one = await asyncio.wait_for(_read_events(f"{BASE}/task/stream/{task_id}", 5), timeout=15)
        check("终态任务只吐 1 条即结束", len(one) == 1, f"len={len(one)}")

        print("\n[4] 不存在的 task_id")
        nf = await asyncio.wait_for(_read_events(f"{BASE}/task/stream/not-exist-{uuid.uuid4().hex[:8]}", 1), timeout=15)
        check("返回 not_found", bool(nf) and nf[0].get("status") == "not_found", str(nf))

        print("\n[5] /sse/tenant：先补历史，再收新事件")
        hist = await _read_events(f"{BASE}/sse/tenant/{TENANT}", 1)
        check("老租户连上收到历史 task_update", bool(hist) and "task_id" in hist[0], str(hist[:1]))

        # 用一个空租户验证"新事件"路径：没有历史干扰，订阅后 publish 必须立刻到达
        fresh_tenant = "900100"

        async def reader_tenant():
            return await _read_events(f"{BASE}/sse/tenant/{fresh_tenant}", 1)

        rt2 = asyncio.create_task(reader_tenant())
        await asyncio.sleep(1.0)
        pub.publish("bus:tenant", json.dumps({"task_id": task_id, "tenant_id": fresh_tenant,
                                              "status": "success", "progress": 100.0, "done": True}))
        ev3 = await asyncio.wait_for(rt2, timeout=20)
        check("租户流收到新事件", bool(ev3) and ev3[0].get("status") == "success", str(ev3[:1]))

        print("\n[6] /sse/_stats 反映当前订阅")
        async with httpx.AsyncClient(timeout=10) as c:
            st = (await c.get(f"{BASE}/sse/_stats")).json()
        check("_stats 可读且含 tenant_subscribers", "tenant_subscribers" in st, str(st))
        pub.close()
    finally:
        async with AsyncSessionLocal() as s:
            await s.execute(delete(DramaRenderTask).where(DramaRenderTask.task_id == task_id))
            await s.commit()

    print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
    if FAIL:
        print("失败项：" + "、".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
