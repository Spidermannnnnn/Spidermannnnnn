from sqlalchemy import Column, Integer, String, Numeric, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from src.db.database import Base
import datetime

class CpsPromoter(Base):
    __tablename__ = "cps_promoter"
    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, nullable=False)
    user_id = Column(Integer, nullable=False)
    rate = Column(Numeric(5,2), default=0.10) # 佣金比例
    balance = Column(Numeric(10,2), default=0)
    status = Column(String(20), default="active")

class CpsLink(Base):
    __tablename__ = "cps_link"
    id = Column(Integer, primary_key=True, index=True)
    promoter_id = Column(Integer, ForeignKey("cps_promoter.id"))
    code = Column(String(64), unique=True, index=True)
    target_script_id = Column(Integer, nullable=True)
    click_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.datetime.now)

class CpsOrderRecord(Base):
    __tablename__ = "cps_order_record"
    id = Column(Integer, primary_key=True, index=True)
    link_id = Column(Integer, ForeignKey("cps_link.id"))
    order_id = Column(Integer)
    amount = Column(Numeric(10,2))
    commission = Column(Numeric(10,2))
    status = Column(String(20), default="pending") # pending / settled / refund
    created_at = Column(DateTime, default=datetime.datetime.now)

class CpsWithdraw(Base):
    __tablename__ = "cps_withdraw"
    id = Column(Integer, primary_key=True, index=True)
    promoter_id = Column(Integer, ForeignKey("cps_promoter.id"))
    amount = Column(Numeric(10,2))
    status = Column(String(20), default="pending")
    bank_info = Column(String(500))
    created_at = Column(DateTime, default=datetime.datetime.now)
