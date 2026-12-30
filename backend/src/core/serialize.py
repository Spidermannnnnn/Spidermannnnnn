"""ORM 对象转 dict 工具，避免直接返回 SQLAlchemy 实例导致 JSON 序列化失败"""
from datetime import datetime, date
from typing import Any


def row_to_dict(obj: Any) -> dict:
    data: dict = {}
    for column in obj.__table__.columns:
        value = getattr(obj, column.name)
        if isinstance(value, (datetime, date)):
            value = value.isoformat()
        data[column.name] = value
    return data


def rows_to_dict(objs) -> list:
    return [row_to_dict(o) for o in objs]
