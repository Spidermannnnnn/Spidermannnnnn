from .user import User
from .asr_task import AsrTask
from .asset import Asset
from .bgm import Bgm
from .bill import BillRecord
from .canvas import Canvas
from .plan import Plan
# from .recharge_order import RechargeOrder
from .redeem_code import RedeemCode
from .render_task import RenderTask
from .drama_render import DramaRenderTask
from .script import Script
from .task_record import TaskRecord
from .tenant import Tenant
from .tenant_subscription import TenantSubscription
from .wallet import Wallet
from .live_stream import LiveStream
from .live_interactive import LiveInteractiveNode
from .rtmp_relay import RtmpRelay
from .live_branch_log import LiveBranchLog
from .danmaku_blacklist import DanmakuBlacklist
from .danmaku_preset import DanmakuPreset
from .live_audit_log import LiveAuditLog
from .digital_human_session import DigitalHumanSession
from .production import ProdAsset, ProdShot, ProdReview, ProdTimeline
from src.core.queue import GenJob

__all__ = [
    "User", "AsrTask", "Asset", "Bgm", "BillRecord", "Canvas",
    "Plan", "RedeemCode", "RenderTask", "DramaRenderTask",
    "Script", "TaskRecord", "Tenant", "TenantSubscription", "Wallet",
    "LiveStream", "LiveInteractiveNode", "RtmpRelay", "LiveBranchLog",
    "DanmakuBlacklist", "DanmakuPreset", "LiveAuditLog", "DigitalHumanSession",
    "ProdAsset", "ProdShot", "ProdReview", "ProdTimeline", "GenJob",
]

# ★ 刀202: 生产四表
# 注：ProdShot 以 .production 为准（已对齐库表 28 列）；GenJob 以 src.core.queue 为准。
# 原冗余第二套模型 prod_tables.py 已清理（备份 prod_tables.py.bak_clean148）；孤儿库表
# gen_job_step / artifact 已评估后 DROP（0 行、无模型/引用，结构备份见 docs/backup/orphan_tables_rebuild.sql）。
