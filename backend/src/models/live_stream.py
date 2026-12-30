from sqlalchemy import Column, Integer, String, Text
from src.db.database import Base
import datetime

class LiveStream(Base):
    __tablename__ = "live_stream"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200))
    stream_key = Column(String(128), unique=True)
    canvas_id = Column(Integer, nullable=True) # 绑定画布短剧，成片循环推流
    avatar_id = Column(Integer, nullable=True)  # 绑定的数字人（AI 主播）
    status = Column(String(32), default="idle") # idle / running / stopped
    rtmp_publish_url = Column(String(512))
    webrtc_play_url = Column(String(512))
    user_id = Column(Integer)
    tenant_id = Column(Integer, nullable=True)
    created_at = Column(String, default=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
