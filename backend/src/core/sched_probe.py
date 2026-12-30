# -*- coding: utf-8 -*-
"""调度器存活探针（P 级：回收器健康巡检）。

语义：``sched:leader`` 租约无主 = 没有任何实例在跑回收器，卡死的渲染任务/分镜
镜头不会被回收，前端会一直转圈。本探针**不摸 DB**，只读本进程调度单例状态与
Redis 租约/心跳，供 nginx / 巡检挂接。

返回结构（``main.py`` 的 ``/healthz/scheduler`` 直接展开进响应）：

- ``alive``：是否有回收器在跑（功能关闭时按未故障处理，见下）。
- ``enabled``：调度器是否被配置启用（``SCHEDULER_ENABLED``）。
- ``leader``：Redis 里当前 leader 持有者实例 tag。
- ``heartbeat``：leader 心跳键是否还在（TTL 内续期）。
- ``local_is_leader``：本进程是否持主。
- ``task_running``：本进程调度协程是否在跑。
- ``last_tick_ago``：距上一轮 tick 的秒数（None = 还没 tick 过）。
- ``last_error``：最近一次选主/ tick 错误（空串 = 无）。

判据（fail-open 思想与 task_scheduler 保持一致）：
- 调度器被显式关闭：``enabled=False``，``alive=True``（这是预期状态，不算故障）。
- Redis 可达：只要租约 ``sched:leader`` 有持有者即 ``alive=True``（leader 可能在
  别的实例）；租约无主才 ``alive=False``。
- Redis 不可达：回退本地协程状态——本进程协程在跑且持主才算 alive。
"""
from __future__ import annotations

import time

from src.config import settings
from src.core.task_scheduler import LEADER_KEY, HB_KEY, scheduler


async def _redis_lease() -> tuple[str | None, bool]:
    """读 Redis 租约与心跳；不可达抛异常由上层兜底。"""
    from src.core.redis_client import get_redis

    rc = get_redis()
    leader = await rc.get(LEADER_KEY)
    hb = await rc.exists(HB_KEY)
    return (leader or None), bool(hb)


async def alive() -> dict:
    """采集调度器存活状态。任何子项失败都收敛进返回 dict，不在此处抛 5xx。"""
    enabled = bool(getattr(settings, "SCHEDULER_ENABLED", True))
    local = {
        "local_is_leader": bool(getattr(scheduler, "is_leader", False)),
        "task_running": scheduler._task is not None and not scheduler._task.done(),
        "last_tick_ago": (
            round(time.time() - scheduler.last_tick_at, 1)
            if getattr(scheduler, "last_tick_at", None)
            else None
        ),
        "last_error": getattr(scheduler, "last_error", "") or "",
    }

    if not enabled:
        return {"alive": True, "enabled": False, "leader": None,
                "heartbeat": None, **local}

    leader: str | None = None
    heartbeat: bool | None = None
    redis_ok = True
    try:
        leader, heartbeat = await _redis_lease()
    except Exception as exc:  # noqa: BLE001 —— Redis 挂了回退本地视角
        redis_ok = False
        local["last_error"] = f"redis:{type(exc).__name__}: {exc}"[:200]

    if redis_ok:
        # 租约有持有者即有回收器在跑（多实例下 leader 未必是本进程）。
        alive = leader is not None
    else:
        # Redis 不可达：只能凭本进程协程是否在跑且持主来判断。
        alive = bool(local["task_running"] and local["local_is_leader"])

    return {
        "alive": alive,
        "enabled": True,
        "leader": leader,
        "heartbeat": heartbeat,
        **local,
    }
