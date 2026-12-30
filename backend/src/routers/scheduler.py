"""任务调度运维接口（后台可见，admin 权限）

注意：这个 router 以前**没有挂载到 app 上**，且里面还有两个坑：
1. ``redis_client.keys(...)`` 在 ``decode_responses=True`` 下拿回来的已经是 str，
   代码又调 ``k.decode()`` → AttributeError（真跑起来就 500）。
2. 它依赖的 ``check_tenant_limit`` / ``release_tenant_task`` 当时并不存在（ImportError）。

现在：租户配额计数走 Redis（多实例共享），调度器状态与手动触发在这里暴露。
"""
from fastapi import APIRouter, Depends, HTTPException

from src.core.rate_limit import redis_client
from src.core.rbac import require_permission
from src.core.redis_client import get_redis
from src.core.task_scheduler import HB_KEY, LEADER_KEY, scheduler

router = APIRouter(prefix="/api/v1/scheduler", tags=["任务调度"])


@router.get("/tenant_stat")
async def tenant_task_stat(_=Depends(require_permission("scheduler:read"))):
    """各租户当前正在跑的任务数（``tenant:task:<id>`` 计数）。"""
    res = {}
    for k in await redis_client.keys("tenant:task:*"):
        key = k.decode() if isinstance(k, bytes) else k
        v = await redis_client.get(k)
        res[key] = int(v or 0)
    return res


@router.post("/set_limit")
async def set_tenant_limit(
    tenant_id: int,
    max_concurrent: int,
    _=Depends(require_permission("scheduler:write")),
):
    if max_concurrent < 1:
        raise HTTPException(status_code=400, detail="max_concurrent 必须 ≥ 1")
    await redis_client.set(f"tenant:limit:{tenant_id}", max_concurrent)
    return {"msg": "租户并发限制已更新", "tenant_id": tenant_id, "max_concurrent": max_concurrent}


@router.get("/status")
async def scheduler_status(_=Depends(require_permission("scheduler:read"))):
    """本实例的调度器状态 + 谁是当前 leader。多实例时只有 leader 的 is_leader 为 true。"""
    holder = None
    holder_alive = None
    try:
        rc = get_redis()
        holder = await rc.get(LEADER_KEY)
        holder_alive = bool(await rc.exists(HB_KEY))
    except Exception:  # noqa: BLE001
        pass
    return {"holder": holder, "holder_alive": holder_alive, **scheduler.snapshot()}


@router.post("/tick")
async def scheduler_tick(force: bool = True, _=Depends(require_permission("scheduler:write"))):
    """手动跑一轮（运维手动回收卡住的任务、或回归用）。

    force=True 时不看租约/去重；force=False 时如果本实例不是 leader 直接拒绝，
    避免多实例手动点两下造成重复执行。
    """
    if not force and not scheduler.is_leader:
        return {"ran": {}, "leader": False, "instance": scheduler.instance}
    ran = await scheduler.tick_once(force=force)
    return {"ran": ran, "leader": scheduler.is_leader, "instance": scheduler.instance}
