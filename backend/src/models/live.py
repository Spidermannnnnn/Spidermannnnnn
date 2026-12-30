# 兼容旧导入路径的别名文件。
# live_stream 表的唯一定义在 src/models/live_stream.py（routers/live.py、worker_live.py、models/__init__.py 从这里取），
# 此处不再重复定义 Table，避免 SQLAlchemy 报 "Table 'live_stream' is already defined"。
from src.models.live_stream import LiveStream  # noqa: F401
