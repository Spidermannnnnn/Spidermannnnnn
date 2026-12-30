# 兼容旧导入路径的别名文件。
# gift_record 表的唯一定义在 src/models/gift.py（routers/gift.py 与 gift_rank 都从这里取），
# 此处不再重复定义 Table，避免 SQLAlchemy 报 "Table 'gift_record' is already defined"。
from src.models.gift import GiftRecord  # noqa: F401
