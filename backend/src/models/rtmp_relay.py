from sqlalchemy import Column, Integer, String
from src.db.database import Base
import datetime

class RtmpRelay(Base):
    __tablename__ = "rtmp_relay"
    id = Column(Integer, primary_key=True, index=True)
    live_stream_id = Column(Integer)
    platform = Column(String(32)) # douyin / kuaishou
    target_rtmp = Column(String(512))
    status = Column(String(32), default="idle")
    user_id = Column(Integer)
