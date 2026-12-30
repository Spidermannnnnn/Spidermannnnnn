from sqlalchemy import BigInteger, Column, Integer, String, Text, Float
from src.db.database import Base
import datetime

class RenderTask(Base):
    __tablename__ = "render_task"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200))
    canvas_id = Column(Integer)
    user_id = Column(Integer)
    status = Column(String(32), default="pending")
    log = Column(Text, default="")
    flow_data = Column(Text)
    video_url = Column(String(512), nullable=True)
    srt_url = Column(String(512), nullable=True)
    # 产物不可变指纹：成片 sha256 + 体积(字节)；库只存 url+sha256+size
    sha256 = Column(String(128), nullable=True)
    file_size = Column(BigInteger, nullable=True)

    # 渲染参数
    width = Column(Integer, default=1080)
    height = Column(Integer, default=1920)
    fps = Column(Integer, default=25)
    # 字幕样式
    sub_font = Column(String(100), default="simhei")
    sub_fontsize = Column(Integer, default=36)
    sub_color = Column(String(32), default="white")
    sub_stroke_color = Column(String(32), default="black")
    sub_stroke_width = Column(Float, default=2.0)
    sub_y = Column(Float, default=0.88) # 垂直位置 0~1
    created_at = Column(String, default=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
