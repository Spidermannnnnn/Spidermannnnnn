from celery import Celery
from src.config import settings

celery = Celery(
    "ai_drama",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["src.tasks.drama_render_task", "src.tasks.prod_shot_task", "src.tasks.timeline_task"]
)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=False,
)

# 关键：把本实例设为「默认 app」。
# 否则 src/tasks 下的 @shared_task 会绑到 Celery 内置默认实例（broker=amqp://localhost:5672），
# 表现为投递时报 [WinError 10061] 连接被拒绝，而 Redis 明明是通的。
celery.set_default()
