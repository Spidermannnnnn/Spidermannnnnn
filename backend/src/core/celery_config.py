from src.core.settings import settings
from urllib.parse import quote_plus

encoded_pwd = quote_plus(settings.REDIS_PASS)
BROKER_URL = f"redis://:{encoded_pwd}@{settings.REDIS_HOST}:{settings.REDIS_PORT}/0"
RESULT_BACKEND = BROKER_URL

# 基础配置
broker_url = BROKER_URL
result_backend = RESULT_BACKEND
task_serializer = "json"
result_serializer = "json"
accept_content = ["json"]
timezone = "Asia/Shanghai"
enable_utc = False

# 任务队列
task_routes = {
    "src.tasks.drama.*": {"queue": "drama"},
}

worker_prefetch_multiplier = 1
worker_concurrency = 2
