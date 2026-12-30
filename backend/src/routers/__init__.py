from .asset import router as asset_router
from .bgm import router as bgm_router
from .avatar import router as avatar_router
from .asr import router as asr_router
from .render_task import router as render_task_router
from .canvas import router as canvas_router
from .canvas_member import router as canvas_member_router

from . import live, live_control, danmaku_preset

# 以下路由模块当前仓库缺失，待补齐后再开放导入：
# from .auth import router as auth_router
# from .script import router as script_router
# from .dashboard import router as dashboard_router

__all__ = [
    "asset_router",
    "bgm_router",
    "avatar_router",
    "asr_router",
    "render_task_router",
    "canvas_router",
    "canvas_member_router",
    "live",
    "live_control",
    "danmaku_preset",
]
