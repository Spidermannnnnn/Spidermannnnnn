"""周期任务调度：单副本（Redis 租约锁）+ 超时任务回收

为什么要它：
- **水平扩容的天花板**之一就是「谁在跑定时任务」。如果每个 worker / 每个实例都跑一遍，
  N 个副本就会把同一个任务执行 N 次（重复扣费、重复回收）；如果只写死在某个进程里，
  那这个进程一重启就没人跑了。正确做法是**租约选主**：谁拿到锁谁跑，锁过期自动切换。
- 渲染任务是「外部副作用 + 数据库状态」的组合：Celery worker 崩了、机器重启了，
  `drama_render_task` 里那条记录会永远停在 `running`，前端一直转圈，用户以为在跑。
  调度器把它回收成 `failed`，前端才能给出「重试」的按钮。

设计：
- 租约：``SET sched:leader <instance> NX EX lease``；已是自己就 ``EXPIRE`` 续约。
  每 ``TICK_SECONDS`` 挑一次主，非 leader 只记录状态、不执行任何 job。
- job 执行时间用 Redis ``SET sched:job:<name> <ts> NX EX interval`` 做**跨实例去重**，
  避免 leader 切换瞬间两个实例都跑一遍。
- 全部 fail-open：Redis 不可用 → 不抢主（宁可这轮不跑，也不要在多实例下重复跑）。

当前 job：
1. ``reap_stuck_render_tasks`` —— 超时未完成/未开始执行的渲染任务标记为 failed。
2. ``reap_stuck_prod_shots`` —— 卡在 queued/generating 的分镜镜头标记为 failed 并退额度。
   （worker 崩了以后镜头会永远 generating：预审一直判 shot_not_ready，重拍接口一直 409）
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from datetime import datetime, timedelta

from sqlalchemy import select

from src.config import settings
from src.core.redis_client import get_redis
from src.db.database import AsyncSessionLocal
from src.models.drama_render import DramaRenderTask
from src.models.production import ProdShot

logger = logging.getLogger(__name__)

LEADER_KEY = "sched:leader"
HB_KEY = "sched:leader:hb"
JOB_KEY = "sched:job:{name}"

# 只删「锁里写的还是那个已无心跳的持有者」的情况，避免和刚抢到锁的竞争者打架
BREAK_LUA = """
if redis.call('GET', KEYS[1]) == ARGV[1] and redis.call('EXISTS', KEYS[2]) == 0 then
  return redis.call('DEL', KEYS[1])
end
return 0
"""


class TaskScheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stopping = False
        self.is_leader = False
        self.last_tick_at: float | None = None
        self.tick_count = 0
        self.last_error = ""
        self.reaped_total = 0
        self.instance = settings.INSTANCE_TAG

    # ---------- 生命周期 ----------
    async def start(self) -> None:
        if self._task or not getattr(settings, "SCHEDULER_ENABLED", True):
            return
        self._stopping = False
        self._task = asyncio.create_task(self._run(), name="task-scheduler")

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._task = None

    # ---------- 选主 ----------
    async def _renew(self) -> None:
        rc = get_redis()
        lease = int(getattr(settings, "SCHEDULER_LEASE_SECONDS", 45))
        hb_ttl = int(getattr(settings, "SCHEDULER_HEARTBEAT_SECONDS", 35))
        await rc.expire(LEADER_KEY, lease)
        await rc.set(HB_KEY, self.instance, ex=hb_ttl)

    async def _elect(self) -> bool:
        """租约 + 心跳。

        为什么要有心跳：只有 TTL 锁的话，leader 进程被 kill -9 之后，别的实例要干等
        整个租约周期（原 90s）才能接管。加一个短 TTL 的心跳键，竞争者发现「锁还在但
        心跳没人续」就主动清锁，接管时间缩到心跳 TTL（默认 35s），再配合 tick 间隔实际更快。

        清锁用 Lua 保证 compare-and-delete 原子：只删「锁里写的还是那个死人」的情况，
        不会误删刚抢到锁的竞争者。
        """
        rc = get_redis()
        lease = int(getattr(settings, "SCHEDULER_LEASE_SECONDS", 45))
        try:
            if await rc.set(LEADER_KEY, self.instance, nx=True, ex=lease):
                await self._renew()
                self.is_leader = True
                return True
            holder = await rc.get(LEADER_KEY)
            if holder == self.instance:
                await self._renew()
                self.is_leader = True
                return True
            # 锁在别人手里：看看对方心跳还在不在
            alive = await rc.exists(HB_KEY)
            if not alive and holder:
                await rc.eval(BREAK_LUA, 2, LEADER_KEY, HB_KEY, holder)
                logger.warning("scheduler 发现死锁占位（%s 无心跳），已清理并尝试接管", holder)
                if await rc.set(LEADER_KEY, self.instance, nx=True, ex=lease):
                    await self._renew()
                    self.is_leader = True
                    return True
            self.is_leader = False
            return False
        except Exception as e:  # noqa: BLE001 —— Redis 挂了就不当 leader，避免重复执行
            self.is_leader = False
            self.last_error = f"elect: {type(e).__name__}: {e}"
            logger.warning("scheduler 选主失败（本轮不执行）: %s", e)
            return False

    # ---------- 主循环 ----------
    async def _run(self) -> None:
        tick = int(getattr(settings, "SCHEDULER_TICK_SECONDS", 15))
        while not self._stopping:
            try:
                self.last_tick_at = time.time()
                self.tick_count += 1
                if await self._elect():
                    await self.tick_once(force=False)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.last_error = f"tick: {type(e).__name__}: {e}"
                logger.warning("scheduler tick 异常: %s", e)
            await asyncio.sleep(tick)

    # ---------- 一轮任务 ----------
    async def tick_once(self, force: bool = False) -> dict:
        """执行一轮 job。force=True 时不看租约与去重（仅供运维/回归手动触发）。"""
        ran: dict[str, int] = {}
        if force or await self._job_due("reap_stuck_render_tasks", 60):
            ran["reap_stuck_render_tasks"] = await self.reap_stuck_render_tasks()
        if force or await self._job_due("reap_stuck_prod_shots", 60):
            ran["reap_stuck_prod_shots"] = await self.reap_stuck_prod_shots()
        return ran

    async def _job_due(self, name: str, interval: int) -> bool:
        try:
            if await get_redis().set(JOB_KEY.format(name=name), int(time.time()), nx=True, ex=interval):
                return True
            return False
        except Exception:  # noqa: BLE001
            return False

    # ---------- job 实现 ----------
    async def reap_stuck_render_tasks(self) -> int:
        """把卡住的渲染任务标记为 failed。

        - ``pending`` 超过 RENDER_TASK_QUEUE_TIMEOUT（默认 30 分钟）：Celery 没接活（worker 没起/队列堵）
        - ``running`` 超过 RENDER_TASK_RUN_TIMEOUT（默认 2 小时）：worker 中途崩了（机器重启、OOM）
        """
        queue_timeout = int(getattr(settings, "RENDER_TASK_QUEUE_TIMEOUT", 1800))
        run_timeout = int(getattr(settings, "RENDER_TASK_RUN_TIMEOUT", 7200))
        now = datetime.utcnow()
        pending_before = now - timedelta(seconds=queue_timeout)
        running_before = now - timedelta(seconds=run_timeout)
        reaped = 0
        async with AsyncSessionLocal() as sess:
            rows = (
                await sess.execute(
                    select(DramaRenderTask).where(
                        (
                            (DramaRenderTask.status == "pending")
                            & (DramaRenderTask.created_at < pending_before)
                        )
                        | (
                            (DramaRenderTask.status == "running")
                            & (DramaRenderTask.created_at < running_before)
                        )
                    )
                )
            ).scalars().all()
            for t in rows:
                why = "排队超时（worker 未取任务）" if t.status == "pending" else "执行超时（worker 失联）"
                t.status = "failed"
                t.error_msg = f"{why}，已由调度器回收（{self.instance}）"
                t.finished_at = now
                reaped += 1
            if reaped:
                await sess.commit()
        if reaped:
            self.reaped_total += reaped
            logger.info("scheduler 回收 %s 个卡住的渲染任务", reaped)
            # 回收的任务如果提交时预扣过额度，必须退还——否则用户额度被永久占用
            from src.core.billing import release_render_minutes
            from src.core.task_events import publish_task_event

            for t in rows:
                try:
                    await release_render_minutes(t.tenant_id, t.task_id, "任务超时回收，退还预扣额度")
                except Exception as e:  # noqa: BLE001
                    logger.warning("回收任务 %s 退还额度失败: %s", t.task_id, e)
                with contextlib.suppress(Exception):
                    # 通知前端：任务已被判死，别在进度条上一直转
                    await publish_task_event(
                        task_id=t.task_id, tenant_id=t.tenant_id, status="failed",
                        progress=float(t.progress or 0.0), name=t.name,
                        error_msg=(t.error_msg or "")[:200], finished_at=t.finished_at,
                    )
        return reaped

    async def reap_stuck_prod_shots(self) -> int:
        """把卡在 queued/generating 的分镜镜头回收成 failed，并退还预扣额度。

        为什么需要：``prod_shot_task`` 在任务体里把镜头置 generating，若 worker 崩、
        容器重启、或任务在队列里丢失，这行就永远停在 generating ——
        结果是预审一直判 ``shot_not_ready``、重拍接口一直 409、前端进度条一直转。
        口径：``updated_at`` 早于 ``PROD_SHOT_TIMEOUT_SECONDS``（默认 30 分钟）即判死。
        """
        timeout = int(getattr(settings, "PROD_SHOT_TIMEOUT_SECONDS", 1800))
        now = datetime.utcnow()
        before = now - timedelta(seconds=timeout)
        reaped: list[ProdShot] = []
        async with AsyncSessionLocal() as sess:
            rows = (
                await sess.execute(
                    select(ProdShot).where(
                        (ProdShot.status.in_(["queued", "generating"]))
                        & (ProdShot.updated_at < before)
                    )
                )
            ).scalars().all()
            for s in rows:
                s.status = "failed"
                s.last_error = f"执行超时/worker 失联，已由调度器回收（{self.instance}）"
                s.updated_at = now
                reaped.append(s)
            if reaped:
                await sess.commit()
        if not reaped:
            return 0
        self.reaped_total += len(reaped)
        logger.info("scheduler 回收 %s 个卡住的分镜镜头", len(reaped))
        from src.core.billing import release_for_meter
        from src.core.task_events import publish_task_event

        for s in reaped:
            if not s.task_id:
                continue
            # 双计量：镜头可能扣的是分钟（本地）或秒（云端），两套都尝试释放。
            # 两套释放都是「按 task_id 幂等 + 没有预扣记录就什么都不做」，所以并试是安全的。
            for meter in ("local", "cloud"):
                try:
                    await release_for_meter(
                        s.tenant_id, s.task_id,
                        meter, "镜头超时回收，退还预扣额度",
                    )
                except Exception as e:  # noqa: BLE001
                    logger.warning("回收镜头 %s 退还(%s)额度失败: %s", s.id, meter, e)
            with contextlib.suppress(Exception):
                await publish_task_event(
                    task_id=s.task_id, tenant_id=s.tenant_id,
                    status="failed", progress=0.0, name=f"分镜 #{s.id}",
                    error_msg=(s.last_error or "")[:200], finished_at=now,
                )
        return len(reaped)

    def snapshot(self) -> dict:
        return {
            "instance": self.instance,
            "enabled": bool(getattr(settings, "SCHEDULER_ENABLED", True)),
            "is_leader": self.is_leader,
            "tick_count": self.tick_count,
            "last_tick_ago": round(time.time() - self.last_tick_at, 1) if self.last_tick_at else None,
            "reaped_total": self.reaped_total,
            "last_error": self.last_error,
            "tick_seconds": int(getattr(settings, "SCHEDULER_TICK_SECONDS", 15)),
            "lease_seconds": int(getattr(settings, "SCHEDULER_LEASE_SECONDS", 45)),
        }


scheduler = TaskScheduler()

__all__ = ["scheduler", "TaskScheduler", "LEADER_KEY"]
