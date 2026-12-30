from sqlalchemy import Column, Integer, String, Text, Float
from src.db.database import Base
import datetime

class Material(Base):
    __tablename__ = "material"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200))
    material_type = Column(String(32))  # avatar / bgm / background / sfx(音效)
    category = Column(String(64), nullable=True)
    tags = Column(String(256), nullable=True) # 逗号分隔标签：温柔,悬疑
    url = Column(String(512))
    duration = Column(Float, nullable=True) # bgm音频时长
    file_size = Column(Integer, nullable=True)
    user_id = Column(Integer)
    tenant_id = Column(Integer, nullable=True)
    created_at = Column(String, default=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
