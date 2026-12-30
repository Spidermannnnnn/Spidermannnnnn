from sqlalchemy.sql import func
"""创作生产线 v2：资产库 / 分镜 / 发布预审。

这一层解决的是「生成之前」和「生成之后」的问题，不是模型能力：
  - prod_asset  角色/场景/道具/服装/音色统一入库，分镜按 id 引用 → 跨集一致性
  - prod_shot   一集 = 若干镜头，镜头级状态机 → 支持「只重跑一条」而不是整条重来
  - prod_review 发布前预审 → 对标平台侧的「发布预审」，避免上架后被下架
"""
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Float, Integer, JSON, String, Text

from src.db.database import Base


class ProdAsset(Base):
    """创作资产（不是文件素材，是「可复用的人/景/物」）。"""

    __tablename__ = "prod_asset"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    drama_id = Column(Integer, nullable=True, index=True)
    kind = Column(String(20), nullable=False, index=True)   # character / scene / prop / costume / voice
    name = Column(String(100), nullable=False)
    description = Column(Text, default="")
    # 参考图：正面/侧面/表情，供生成时做角色一致性
    ref_images = Column(JSON, default=list)
    # 结构化三视图/表情视角：{front, side, back, expression:[url...]}；
    # 老数据 ref_images 为扁平列表，views 为空时按 ref_images 兜底取用。
    views = Column(JSON, default=dict)
    # 角色一致性种子：同一角色跨镜头/跨集复用同一 seed，降低换脸漂移
    seed = Column(String(64), nullable=True)
    # 是否允许跨集/跨剧目复用（False 则仅当前剧目可见）
    cross_drama = Column(Boolean, default=True)
    # 一致性元数据：参考图指纹、特征摘要等，供后续一致性校验钩子使用
    consistency = Column(JSON, default=dict)
    voice_id = Column(String(64), nullable=True)            # 音色 id（edge-tts / 火山 / 自训练）
    thumb_url = Column(String(512), nullable=True)
    # 团队共享：True 则同租户成员在素材库可见；owner_id 记录创建人，便于回收归属
    owner_id = Column(Integer, nullable=True, index=True)
    shared = Column(Boolean, default=False)
    meta = Column(JSON, default=dict)                       # 性别、年龄、服装、seed 等自由字段
    status = Column(String(16), default="ready")             # draft / ready / archived
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=datetime.utcnow)


class ProdShot(Base):
    """分镜：一集里的一条镜头。"""

    __tablename__ = "prod_shot"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    drama_id = Column(Integer, nullable=False, index=True)
    episode = Column(Integer, default=1, nullable=False)
    seq = Column(Integer, default=1, nullable=False)
    title = Column(String(120), default="")
    prompt = Column(Text, default="")
    dialogue = Column(Text, default="")                     # 台词：本地数字人链路的 TTS 输入
    voice_id = Column(String(64), nullable=True)            # 覆盖角色音色（为空则取角色资产）
    duration_sec = Column(Float, default=5.0)
    aspect = Column(String(10), default="9:16")
    # 绑定的资产 id（角色可多个，同框最多 3 个，和主流工具的「多角色同框」对齐）
    character_ids = Column(JSON, default=list)
    scene_id = Column(Integer, nullable=True)
    provider = Column(String(20), default="auto")           # auto / mock / local / api
    model_id = Column(String(64), nullable=True, index=True)  # 模型池内具体模型 ID（model_registry）
    quality = Column(String(10), default="draft")           # draft 样片 / final 成片
    status = Column(String(20), default="draft", index=True)  # draft/queued/generating/ready/failed/approved
    task_id = Column(String(64), nullable=True, index=True)
    output_url = Column(String(512), default="")
    last_error = Column(Text, default="")
    version = Column(Integer, default=1)                    # 每重拍一次 +1，前端可对比历史
    # 重拍轮次 / 关键帧 / 渲染分辨率 / 去重哈希（与库表 prod_shot 对齐）
    take_no = Column(Integer, default=1)
    keyframe_url = Column(String(1024), nullable=True)
    last_frame_url = Column(String(1024), nullable=True)
    # 宫格分镜方案：{layout:"9"|"25", options:[{angle, prompt, ref_url}]}，多角度镜头候选
    shot_grid = Column(JSON, default=dict)
    # 灯光预设：{key: 主光位, rim: 轮廓光, preset: 预设名, note}
    lighting = Column(JSON, default=dict)
    # 画面推演：{prev_keyframe, next_keyframe, direction}；关键帧前后补画面/转场
    extend = Column(JSON, default=dict)
    # 复刻来源视频 URL：给爆款参考片解析镜头语言后一键复刻（留空则非复刻）
    replay_url = Column(String(1024), nullable=True)
    render_w = Column(Integer, nullable=True)
    render_h = Column(Integer, nullable=True)
    dup_hash = Column(String(128), nullable=True)
    # 产物不可变指纹：落片 sha256 + 体积(字节)；库里只存 url+sha256+size
    sha256 = Column(String(128), nullable=True)
    file_size = Column(BigInteger, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=datetime.utcnow)


class ProdReview(Base):
    """发布预审：上架前跑规则，输出可复核的问题清单。"""

    __tablename__ = "prod_review"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    drama_id = Column(Integer, nullable=False, index=True)
    status = Column(String(16), default="pending")           # pending / approved / rejected
    score = Column(Integer, default=0)                       # 0-100，越高越稳
    issues = Column(JSON, default=list)                       # [{level, code, message, shot_id}]
    note = Column(Text, default="")
    reviewer_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    decided_at = Column(DateTime, nullable=True)

class ProdTimeline(Base):
    """多轨时间轴：视频轨（分镜顺序 + 转场）、字幕轨、配乐轨，导出即成片。

    config 结构（缺省即默认）：
    {
      "transition": {"type": "fade", "duration": 0.4},
      "subtitle": {"enabled": true, "font_size": 26, "color": "white", "margin_v": 80},
      "bgm": {"url": "", "volume": 0.3},
      "size": "1080x1920", "fps": 30
    }
    """

    __tablename__ = "prod_timeline"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    drama_id = Column(Integer, nullable=False, index=True)
    episode = Column(Integer, default=1, nullable=False)
    config = Column(JSON, default=dict)
    status = Column(String(16), default="draft")     # draft / queued / exporting / ready / failed
    task_id = Column(String(64), nullable=True, index=True)
    output_url = Column(String(512), default="")
    # 产物不可变指纹 + 版本号：重导出 version+1，旧版本保留为历史，不物理删除
    sha256 = Column(String(128), nullable=True)
    file_size = Column(BigInteger, nullable=True)
    version = Column(Integer, default=1)
    duration = Column(Float, default=0.0)
    last_error = Column(Text, default="")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=datetime.utcnow)
