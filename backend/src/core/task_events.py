"""渲染任务进度事件（走 Redis 总线，谁在跑任务、谁在看进度可以不是同一个进程）。

Celery worker 里跑渲染的是独立进程，浏览器 SSE 连的是 FastAPI 的某个 worker，
两边进程内互相看不见，所以进度必须走总线：
    worker → bus.publish("task", payload) → 每个 API 进程 → 本地 SSE 队列 → 浏览器
"""
from __future__ import annotations

import logging

from src.core.bus import bus

logger = logging.getLogger(__name__)

TASK_CH = "task"        # 按 task_id 精确订阅
TENANT_CH = "tenant"    # 按 tenant_id 订阅，用于后台「全局任务通知」

TERMINAL = ("success", "failed", "done", "cancelled")


def _normalize(status: str) -> str:
    # 前端 DramaCanvas 用 status === 'done' 关闭弹窗，这里保持原状态 + 额外 done 标记
    return status or "unknown"


async def publish_task_event(
    *,
    task_id: str,
    status: str,
    progress: float = 0.0,
    tenant_id=None,
    name: str = "",
    output_path: str = "",
    error_msg: str = "",
    finished_at=None,
) -> None:
    """广播一条任务进度。失败不影响主流程（任务跑完比通知重要）。"""
    payload = {
        "task_id": task_id,
        "status": _normalize(status),
        "progress": round(float(progress or 0.0), 2),
        "done": status in TERMINAL,
        "name": name,
        "output_path": output_path or "",
        "error_msg": error_msg or "",
        "finished_at": finished_at.isoformat() if finished_at else None,
    }
    await bus.publish(TASK_CH, payload)
    if tenant_id is not None:
        await bus.publish(TENANT_CH, {**payload, "tenant_id": str(tenant_id)})


__all__ = ["TASK_CH", "TENANT_CH", "TERMINAL", "publish_task_event"]
