from pydantic import BaseModel, ConfigDict
from typing import Optional


class DramaOut(BaseModel):
    id: int
    title: str
    cover: Optional[str] = None
    desc: Optional[str] = None
    description: Optional[str] = None
    price: float = 0.0
    final_video_url: Optional[str] = None
    video_url: Optional[str] = None
    free_preview_sec: int = 0
    status: str = "published"
    owned: bool = False
    # 合规标识（观众端展示用）
    ai_generated: bool = True
    ai_label_text: Optional[str] = None
    filing_no: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PayCreateReq(BaseModel):
    drama_id: int


class PayCreateOut(BaseModel):
    paid: bool
    already_owned: bool = False
    drama_id: int
    balance: Optional[float] = None
    order_no: Optional[str] = None


class DramaAdminCreate(BaseModel):
    title: str
    cover: Optional[str] = None
    description: Optional[str] = None
    price: float = 0.0
    final_video_url: Optional[str] = None
    free_preview_sec: int = 0
    status: str = "draft"  # 默认不对外; 上架需显式走发布校验
    sort: int = 0
    tenant_id: Optional[int] = 0
    # 合规
    filing_no: Optional[str] = None
    ai_generated: bool = True
    ai_label_text: Optional[str] = "本剧由AI生成"
    asset_license: Optional[str] = None
    compliance_note: Optional[str] = None


class DramaAdminUpdate(BaseModel):
    title: Optional[str] = None
    cover: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    final_video_url: Optional[str] = None
    free_preview_sec: Optional[int] = None
    status: Optional[str] = None
    sort: Optional[int] = None
    filing_no: Optional[str] = None
    ai_generated: Optional[bool] = None
    ai_label_text: Optional[str] = None
    asset_license: Optional[str] = None
    compliance_note: Optional[str] = None


class StatusUpdate(BaseModel):
    status: str  # published / draft / offline


class DramaAdminOut(DramaAdminCreate):
    id: int
    created_at: Optional[str] = None
    purchase_count: int = 0
    # 合规状态：complete / missing_filing / missing_license
    compliance_status: str = "unknown"
