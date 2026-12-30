from sqlalchemy.sql import func
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, ForeignKey, Numeric, Boolean
from src.db.database import Base
from datetime import datetime


class Drama(Base):
    """对外可售卖的短剧作品（观众端列表/播放用）"""
    __tablename__ = "drama"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    cover = Column(String(512), nullable=True)            # 封面图 URL
    description = Column(Text, nullable=True)             # 简介
    price = Column(Numeric(12, 2), default=0.0, nullable=False)    # 解锁价格，0 表示免费
    final_video_url = Column(String(512), nullable=True)  # 成片播放地址
    free_preview_sec = Column(Integer, default=0)         # 免费试看秒数
    status = Column(String(20), default="draft", index=True)  # draft / published / offline; published 需显式走发布校验
    sort = Column(Integer, default=0)                     # 排序，越大越靠前
    tenant_id = Column(Integer, nullable=True, index=True)
    created_at = Column(DateTime, server_default=func.now())

    # ---- 合规字段（《微短剧发展管理办法》2026-09-01 施行后必需） ----
    filing_no = Column(String(64), nullable=True)          # 备案号，如「网剧审字（2026）第001号」
    ai_generated = Column(Boolean, default=True, nullable=False)   # 是否 AI 生成内容（决定是否强制打标）
    ai_label_text = Column(String(128), default="本剧由AI生成", nullable=True)  # 观众端展示的 AI 标识文案
    asset_license = Column(String(512), nullable=True)     # 素材授权说明/授权书链接（人脸、音乐、字体等）
    compliance_note = Column(Text, nullable=True)          # 合规备注（审核意见、待补材料清单）


class DramaPurchase(Base):
    """剧目解锁记录（谁在什么时候花了多少钱解锁哪部剧）"""
    __tablename__ = "drama_purchase"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    drama_id = Column(Integer, ForeignKey("drama.id"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), default=0.0)                   # 实付金额
    order_no = Column(String(64), unique=True, index=True)
    created_at = Column(DateTime, server_default=func.now())

