from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.sql import func
from src.db.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    nickname = Column(String(64), nullable=True)
    is_superuser = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True, nullable=False, server_default="true")
    # 业务数据（剧目/画布/钱包/分镜）全部按 tenant_id 分区，
    # 这个列之前只存在于数据库、没映射到模型，导致 tenant_of() 永远拿到 0、所有租户数据都查不到
    tenant_id = Column(Integer, nullable=False, index=True)  # 无 default: 忘赋值时让库层报错, 不要静默落 0
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    @property
    def is_admin(self) -> bool:
        return bool(self.is_superuser)
