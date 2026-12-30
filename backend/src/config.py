# -*- coding: utf-8 -*-
import os
from typing import List
from urllib.parse import quote

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_SECRET_KEY = "CHANGE-ME-SECRET-KEY-2026-DH-SAAS"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",              # 🔒 保持 ignore: .env 里多写不炸; 但也意味着「写错字段名静默失效」——本轮就栽这儿
        case_sensitive=False,
    )

    # ================= 运行环境 =================
    ENV: str = "development"
    DEBUG: bool = True
    DOCS_ENABLED: bool | None = None
    HOST: str = "http://localhost"
    PUBLIC_DOMAIN: str = ""

    # 🔒【新增】开发态总闸 —— 昨晚 mock-pay/dev-sim 404 的真凶: 这字段原来压根不存在
    #    DEV_MODE=false 时 dev_only 让口子物理 404; 本地验钱路 .env 写 DEV_MODE=true
    DEV_MODE: bool = True            # ⚠️ 生产 .env 必须写 false
    # 🔒【新增】本实例是否认领 gen_job 任务(8100=true / 8101=false, 别俩崽抢一筐)
    ENABLE_GEN_WORKER: bool = True
    # 🔒【新增】/storage 出口: key 形如 "{tenant_id}/xxx" 时校验前缀(租户列落地前先关着)
    STORAGE_TENANT_GUARD: bool = False
    LOG_LEVEL: str = "INFO"

    # ================= 数据库 =================
    DATABASE_URL: str | None = None
    # 迁移专用连接（表 owner / 超级用户）：alembic 执行 DDL 用它；缺省回退 DATABASE_URL。
    # 本机现役库 owner=postgres（本机 trust 空密码）；容器化后 POSTGRES_USER 即 owner。
    DB_ADMIN_URL: str | None = None
    DB_DRIVER: str = "postgresql+asyncpg"
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 5434
    DB_USER: str = "drama_app"
    DB_PASS: str = Field(default="dh_saas", repr=False)
    DB_NAME: str = "dh_saas"

    # ================= Redis =================
    REDIS_URL: str | None = None
    REDIS_HOST: str = "127.0.0.1"
    REDIS_PORT: int = 6379
    REDIS_PASS: str = ""
    REDIS_MAX_CONNECTIONS: int = 20
    REDIS_BROKER_URL: str = ""
    REDIS_BACKEND_URL: str = ""

    # ================= 鉴权 =================
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    ALGORITHM: str = "HS256"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    JWT_EXPIRE_MINUTES: int = 1440
    INTERNAL_TOKEN: str = ""
    ADMIN_TOKEN: str = ""
    CALLBACK_SECRET: str = ""
    PERSONAL_NOTIFY_SECRET: str = ""     # 个人收款回调 HMAC 密钥，生产必填

    # 🔒【新增】钱口子闸 —— recharge_order.py 里要用, 原来也没有, getattr 兜底才没炸
    RECHARGE_MAX: float = 10000   # 🔒 单笔充值上限(元); 标 float, .env 的 '10000' 自动 coerce
    DEV_TOKEN: str = "dev-local-please-change"   # 跟文件尾巴那个 AI_DRAMA_DEV_TOKEN 对齐, 见下

    # ================= 注册 / 验证码 =================
    REGISTER_CAPTCHA_ENABLED: bool = False
    REGISTER_CODE_TTL: int = 300
    REGISTER_CODE_RESEND_INTERVAL: int = 60
    REGISTER_CODE_LENGTH: int = 6
    MAIL_SMTP_HOST: str = ""
    MAIL_SMTP_PORT: int = 465
    MAIL_SMTP_USER: str = ""
    MAIL_SMTP_PASSWORD: str = ""
    MAIL_SMTP_SSL: bool = True
    MAIL_FROM: str = ""
    SMS_PROVIDER: str = ""
    SMS_ACCESS_KEY: str = ""
    SMS_SECRET_KEY: str = ""
    SMS_SIGN_NAME: str = ""
    SMS_TEMPLATE_CODE: str = ""

    # ================= CORS =================
    CORS_ORIGINS: List[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8080",
        "http://localhost:8080",
    ]
    CORS_ORIGIN_REGEX: str = (
        r"http://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}"
        r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
        r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):\d+"
    )

    # ================= MinIO / 对象存储 =================
    MINIO_ENABLED: bool = True
    MINIO_ENDPOINT: str = "127.0.0.1:9000"
    MINIO_ACCESS_KEY: str = "admin"
    MINIO_SECRET_KEY: str = "admin123"
    MINIO_ROOT_USER: str = "admin"
    MINIO_ROOT_PASS: str = "admin123"
    MINIO_ROOT_PASSWORD: str = "admin123"
    MINIO_SECURE: bool = False
    MINIO_PUBLIC_BASE: str = "/storage"
    MINIO_BUCKET: str = "dh-saas"
    MINIO_BUCKET_ASSETS: str = "drama-assets"
    MINIO_BUCKET_RENDER: str = "drama-output"
    MINIO_BUCKET_SCRIPT: str = "drama-script"
    MINIO_BUCKET_BGM: str = "drama-bgm"
    MINIO_BUCKET_VIDEO: str = "drama-video"
    MINIO_BUCKET_AUDIO: str = "drama-audio"

    # ================= 播放地址 =================
    CDN_ENABLED: bool = False
    CDN_BASE_URL: str = ""
    CDN_AUTH_KEY: str = ""
    PLAY_URL_EXPIRE: int = 14400
    PLAY_URL_REQUIRE_OWNED: bool = False

    # ================= SSE 加固（🔒 新增一坨, 治昨晚那俩裸口）=================
    # EventSource 带不了 Authorization 头 → 走 query token; 这三开关让"匿名放行"变成"可选严"
    SSE_AUTH_REQUIRED: bool = False      # true = 没 token 直接 401(前端必须改 EventSource 带 ?token=)
    SSE_ALLOW_QUERY_TOKEN: bool = True   # 允许 ?token= 换身份(配 SSE_AUTH_REQUIRED 用)
    SSE_TENANT_GUARD: bool = True        # 填了 tenant_id 就跟 token 里的比对, 串租户 403
    SSE_PING_SECONDS: int = 20           # 保活注释行间隔
    SSE_MAX_SUBS_PER_KEY: int = 64       # 单 task/tenant 最多挂几个连接, 防fd打穿
    SSE_UNAUTH_MAX_CONNS: int = 8        # 匿名模式下单进程总连接上限, 超了 429

    # ================= 业务 =================
    CPS_RATE: float = 0.12
    BGM_DEFAULT_VOLUME: float = 0.3

    # ================= 火山 =================
    VOLC_AK: str = ""
    VOLC_SK: str = ""
    VOLC_ACCESS_KEY: str = ""
    VOLC_SECRET_KEY: str = ""
    VOLC_APPID: str = ""
    VOLC_CLUSTER: str = "volcano_tts"

    # ================= 大模型 =================
    LLM_API_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_BASE_URL: str = ""
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = ""
    DEEPSEEK_MODEL: str = "deepseek-chat"

    # ================= 生成层 Provider =================
    VIDEO_PROVIDER: str = "auto"
    VIDEO_API_BASE: str = ""
    VIDEO_API_KEY: str = ""
    VIDEO_API_MODEL: str = "seedance-2.5"
    # 云端视频（火山方舟 Seedance，异步任务：提交 → 轮询 → 下载）
    VIDEO_API_RESOLUTION: str = "720p"      # 480p / 720p / 1080p / 4k
    VIDEO_API_WATERMARK: bool = True
    VIDEO_API_GENERATE_AUDIO: bool = False
    VIDEO_POLL_INTERVAL: float = 5.0        # 轮询间隔（秒）
    VIDEO_POLL_TIMEOUT: float = 600.0       # 单镜头云端任务总超时（秒）
    VIDEO_LOCAL_ENABLED: bool = False
    SHOT_DRAFT_COST_PER_MIN: float = 0.5
    SHOT_FINAL_COST_PER_MIN: float = 2.0
    SHOT_MAX_DURATION_SEC: int = 30
    VIDEO_LOCAL_MIN_FREE_GB: float = 5.0

    CLOUD_COST_PER_SEC: float = 0.605
    CLOUD_PRICE_PER_SEC: float = 1.8
    CLOUD_MIN_PURCHASE_SEC: int = 10

    TIMELINE_EXPORT_COST_PER_MIN: float = 1.0

    # ================= 审核 =================
    MODERATION_VISION_PROVIDER: str = "zhipu"
    MODERATION_VISION_BASE: str = "https://open.bigmodel.cn/api/paas/v4"
    MODERATION_VISION_KEY: str = ""
    MODERATION_VISION_MODEL: str = "glm-4.6v-flash"
    VOLC_ARK_BASE: str = "https://ark.cn-beijing.volces.com/api/v3"
    VOLC_ARK_KEY: str = ""
    VOLC_ARK_VISION_MODEL: str = ""
    MODERATION_API_BASE: str = ""
    MODERATION_API_KEY: str = ""
    MODERATION_MAX_SHOTS: int = 3
    MODERATION_UNVERIFIED_AS_MAJOR: bool = False
    MODERATION_FAIL_CLOSED: bool = True

    # ================= 支付 =================
    WX_APPID: str = ""
    WX_MCHID: str = ""
    WX_NOTIFY_URL: str = ""
    WX_API_V3_KEY: str = ""
    WX_PLATFORM_CERT_PATH: str = ""
    WX_SERIAL_NO: str = ""
    WX_PRIVATE_KEY_PATH: str = ""

    ALIPAY_APP_ID: str = ""
    ALIPAY_SELLER_ID: str = ""
    ALIPAY_PUBLIC_KEY: str = ""
    ALIPAY_PRIVATE_KEY: str = ""
    ALIPAY_GATEWAY: str = "https://openapi.alipay.com/gateway.do"
    ALIPAY_NOTIFY_URL: str = ""

    PAY_PROVIDER: str = "mock"
    PAY_MOCK_ENABLED: bool = True        # 原来就有; 现在跟 DEV_MODE 串成一道闸

    # ================= 池 / 并发 =================
    DB_POOL_SIZE: int = 15
    DB_MAX_OVERFLOW: int = 5
    DB_TOTAL_CONNECTION_BUDGET: int = 90
    DB_PROCESS_COUNT: int = 4
    DB_POOL_TIMEOUT: int = 10
    DB_POOL_RECYCLE: int = 1800
    DB_POOL_PRE_PING: bool = True
    DB_SQL_ECHO: bool = False

    USER_CACHE_TTL: int = 300
    USER_CACHE_L1_TTL: int = 30
    USER_CACHE_ENABLED: bool = False

    READ_CACHE_ENABLED: bool = True
    READ_CACHE_TTL: int = 30

    CDN_LIST_S_MAXAGE: int = 60
    CDN_DETAIL_S_MAXAGE: int = 120
    DRAMA_LIST_WITH_TOTAL: bool = True

    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_WINDOW: int = 60
    RATE_LIMIT_READ: int = 600
    RATE_LIMIT_WRITE: int = 60
    RATE_LIMIT_GLOBAL_READ: int = 6000
    RATE_LIMIT_GLOBAL_WRITE: int = 600
    RATE_LIMIT_TRUST_XFF: bool = True
    # 🔒 挂 nginx(8080) 之后务必填 "127.0.0.1/32,::1/128", 不然谁都能伪造 XFF 绕限流
    RATE_LIMIT_TRUSTED_PROXIES: str = ""

    HOTSPOT_ENABLED: bool = True
    HOTSPOT_DRAMA_QPM: int = 500
    HOTSPOT_CACHE_TTL: int = 600

    BUS_ENABLED: bool = True
    INSTANCE_ID: str = ""

    SCHEDULER_ENABLED: bool = True
    SCHEDULER_TICK_SECONDS: int = 15
    SCHEDULER_LEASE_SECONDS: int = 45
    SCHEDULER_HEARTBEAT_SECONDS: int = 35
    RENDER_TASK_QUEUE_TIMEOUT: int = 1800
    RENDER_TASK_RUN_TIMEOUT: int = 7200
    PROD_SHOT_TIMEOUT_SECONDS: int = 1800
    TTS_TIMEOUT_SECONDS: int = 20

    TENANT_STRICT_MODE: bool = os.getenv("TENANT_STRICT_MODE", "false").lower() in ("1", "true", "yes", "on")
    DEFAULT_TENANT_ID: int = 0     # 仅兜底用; users.tenant_id 已落地, TENANT_STRICT_MODE=True 时不再走到

    COMPLIANCE_STRICT: bool = True

    AI_WATERMARK_ENABLED: bool = True
    AI_WATERMARK_TEXT: str = "本剧由AI生成"
    AI_WATERMARK_POSITION: str = "bottom_right"
    AI_WATERMARK_FONT: str = ""

    FFMPEG_BIN: str = ""
    FFPROBE_BIN: str = ""
    RENDER_OUTPUT_DIR: str = "./output_drama"
    RENDER_TMP_DIR: str = "./tmp_render"
    RENDER_TIMEOUT_PER_MIN: int = 120

    EDGE_TTS_SRC: str = r"E:\Project\edge-tts-master\src"
    EDGE_TTS_VOICE: str = "zh-CN-XiaoxiaoNeural"
    EDGE_TTS_RATE: str = ""
    EDGE_TTS_PYTHON: str = ""

    MUSETALK_ROOT: str = r"E:\Project\MuseTalk"
    MUSETALK_PYTHON: str = r"E:\Project\MuseTalk\.venv\Scripts\python.exe"
    MUSETALK_VERSION: str = "v15"
    MUSETALK_BATCH_SIZE: int = 2
    MUSETALK_USE_FLOAT16: bool = True
    MUSETALK_GPU_ID: int = 0
    MUSETALK_FPS: int = 25

    # ================= 本地模型总闸 =================
    # auto：按成本与可用性自动选（本地→云端→mock）；local：强制本地链路；api：强制云端；mock：仅开发样片
    MODEL_BACKEND: str = "auto"
    # TTS 选择：edge（微软在线）/ cosyvoice（本地 CosyVoice3）/ auto（先本地后 edge）
    TTS_PROVIDER: str = "auto"
    # 成片音轨总闸：True=按台词合成 TTS 出声，False=保持静音。.env 写入即生效。
    ENABLE_TTS_AUDIO: bool = False

    # ================= 人脸 / 特征向量精排（P4-1） =================
    # auto：优先本地 insightface，其次远端 HTTP 服务，都不可用回退启发式；
    # insightface：强制本地；remote：强制远端 HTTP 服务；none：关闭向量精排
    FACE_EMBED_PROVIDER: str = "auto"
    FACE_EMBED_MODEL: str = "buffalo_sc"    # insightface 模型名（buffalo_sc / buffalo_s / buffalo_l）
    # 本地模型根目录（其下 models/<model> 或直接 <model> 放 onnx）；空则用工程内 models/insightface。
    # 注意：服务以 LocalSystem 运行时读不到用户家目录 ~/.insightface，必须用工程内固定目录，避免触发在线下载卡死。
    FACE_EMBED_MODEL_ROOT: str = ""
    FACE_EMBED_DEVICE: str = "CPU"          # CPU / CUDA
    FACE_EMBED_REMOTE_URL: str = ""        # 远端 embedding 服务地址（POST 图片 URL，返回向量）
    FACE_EMBED_REMOTE_TOKEN: str = ""
    FACE_EMBED_TIMEOUT: float = 10.0

    # ================= Wan2.2-5B（文生/图生视频） =================
    WAN2_ENABLED: bool = False
    WAN2_ROOT: str = r"E:\Project\Wan2.2-main"
    WAN2_CKPT_DIR: str = ""            # 权重目录；空则按 WAN2_ROOT/weights 探测
    WAN2_PYTHON: str = ""              # 独立 venv 解释器；空则用后端主 venv
    WAN2_TASK: str = "ti2v-5B"         # t2v-5B / i2v-5B / ti2v-5B
    WAN2_GPU_ID: int = 0
    WAN2_FRAME_COUNT: int = 81
    WAN2_MIN_FREE_GB: float = 12.0     # 可用内存/显存门槛，不足即判不可用

    # ================= CosyVoice3（本地 TTS，HTTP 服务 :8190） =================
    COSYVOICE_ENABLED: bool = False
    COSYVOICE_BASE_URL: str = "http://127.0.0.1:8190"
    COSYVOICE_TIMEOUT: float = 180.0     # CPU 推理慢，留足超时（秒）
    COSYVOICE_VOICE: str = ""            # 预置音色 / 参考音色名；空走 zero-shot 默认参考音
    # 兼容旧子进程口径（HTTP 模式不再使用，保留字段不破坏既有 .env）
    COSYVOICE_ROOT: str = ""
    COSYVOICE_PYTHON: str = ""

    LIVEPORTRAIT_URL: str = ""
    COMFYUI_API: str = ""
    COMFY_GATEWAY_PORT: int = 8081

    # ---------------------------------------------------------------- 兼容/派生
    @property
    def INSTANCE_TAG(self) -> str:
        if self.INSTANCE_ID:
            return self.INSTANCE_ID
        try:
            return f"{socket.gethostname()}:{os.getpid()}"
        except Exception:  # noqa: BLE001
            return "unknown"

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() in {"prod", "production"}

    # 🔒 dev 口子总闸: 两把钥匙得同时转, 少一把就物理隐身
    @property
    def DEV_UNLOCKED(self) -> bool:
        return bool(self.DEV_MODE) and bool(self.PAY_MOCK_ENABLED) and (not self.is_production)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return []
            if value.startswith("["):
                return value
            return [i.strip() for i in value.split(",") if i.strip()]
        return value

    @model_validator(mode="after")
    def _assemble_urls(self):
        def _async_database_url(url: str) -> str:
            if url.startswith("postgresql://"):
                return "postgresql+asyncpg://" + url[len("postgresql://"):]
            if url.startswith("postgres://"):
                return "postgresql+asyncpg://" + url[len("postgres://"):]
            return url

        if not self.DATABASE_URL:
            driver = self.DB_DRIVER.strip().lower()
            if driver in ("postgresql", "postgres"):
                driver = "postgresql+asyncpg"
            password = f":{quote(self.DB_PASS, safe='')}" if self.DB_PASS else ""
            self.DATABASE_URL = (
                f"{driver}://{quote(self.DB_USER, safe='')}{password}"
                f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
            )
        else:
            self.DATABASE_URL = _async_database_url(self.DATABASE_URL)

        if not self.REDIS_URL:
            password = f":{quote(self.REDIS_PASS, safe='')}@" if self.REDIS_PASS else ""
            self.REDIS_URL = f"redis://{password}{self.REDIS_HOST}:{self.REDIS_PORT}/0"
        if not self.REDIS_BROKER_URL:
            self.REDIS_BROKER_URL = self.REDIS_URL
        if not self.REDIS_BACKEND_URL:
            self.REDIS_BACKEND_URL = self.REDIS_URL

        if self.DOCS_ENABLED is None:
            self.DOCS_ENABLED = self.DEBUG

        # ---- MinIO 三套变量名归一 ----
        if not self.MINIO_ACCESS_KEY or self.MINIO_ACCESS_KEY == "admin":
            self.MINIO_ACCESS_KEY = self.MINIO_ROOT_USER or self.MINIO_ACCESS_KEY
        if not self.MINIO_SECRET_KEY or self.MINIO_SECRET_KEY == "admin123":
            self.MINIO_SECRET_KEY = (
                self.MINIO_ROOT_PASSWORD
                or self.MINIO_ROOT_PASS
                or os.getenv("MINIO_SECRET_KEY", "")
                or "admin123"
            )
        if not self.VOLC_ACCESS_KEY:
            self.VOLC_ACCESS_KEY = self.VOLC_AK
        if not self.VOLC_SECRET_KEY:
            self.VOLC_SECRET_KEY = self.VOLC_SK

        # ---- 🔒 两套 dev token 变量名对齐: AI_DRAMA_DEV_TOKEN 赢了才算数 ----
        _env_token = os.getenv("AI_DRAMA_DEV_TOKEN")
        if _env_token:
            self.DEV_TOKEN = _env_token

        # ---- 🔒 生产环境把 dev 闸硬掰下来, 任凭 .env 写啥 ----
        if self.is_production:
            self.DEV_MODE = False
            self.PAY_MOCK_ENABLED = False
            self.DOCS_ENABLED = False if not self.DEBUG else self.DOCS_ENABLED

        endpoint = self.MINIO_ENDPOINT.strip()
        if endpoint.startswith("http://"):
            self.MINIO_ENDPOINT = endpoint[len("http://"):]
            self.MINIO_SECURE = False
        elif endpoint.startswith("https://"):
            self.MINIO_ENDPOINT = endpoint[len("https://"):]
            self.MINIO_SECURE = True
        return self

    def assert_production_ready(self) -> None:
        """生产启动前校验 —— 开发态直接 return(你本地 ENV=development 就是走这条)。"""
        if not self.is_production:
            return
        problems = []
        secret = (self.SECRET_KEY or "").lower()
        if self.SECRET_KEY == DEFAULT_SECRET_KEY or len(self.SECRET_KEY) < 32 or "change-me" in secret:
            problems.append("SECRET_KEY 必须替换为至少 32 位的随机值")
        if "*" in self.CORS_ORIGINS:
            problems.append("CORS_ORIGINS 生产环境不允许使用 *")
        if not self.DEBUG and self.DOCS_ENABLED:
            problems.append("生产环境应关闭 DOCS_ENABLED")
        if self.MINIO_SECRET_KEY == "admin123":
            problems.append("MinIO 密钥仍是 admin123")
        if self.DEV_MODE or self.PAY_MOCK_ENABLED:
            problems.append("DEV_MODE / PAY_MOCK_ENABLED 生产必须为 false")
        if not self.CALLBACK_SECRET:
            problems.append("CALLBACK_SECRET 为空 → 支付回调会一直 503")
        pn = (self.PERSONAL_NOTIFY_SECRET or "").strip()
        if not pn or pn == "dev-insecure-change-me":
            problems.append("PERSONAL_NOTIFY_SECRET 未配置 → 个人收款回调可被任意伪造")
        elif len(pn) < 16:
            problems.append("PERSONAL_NOTIFY_SECRET 过短（需 >=16 字节）")
        if self.RATE_LIMIT_TRUST_XFF and not self.RATE_LIMIT_TRUSTED_PROXIES:
            problems.append("开了 TRUST_XFF 却没填 TRUSTED_PROXIES, 限流可被伪造 XFF 绕过")
        if any("CHANGE-ME" in u or "replace-with" in u for u in (self.DATABASE_URL or "", self.REDIS_URL or "")):
            problems.append("数据库/Redis 仍在使用示例配置")
        if problems:
            raise RuntimeError("生产配置校验失败: " + "；".join(problems))


settings = Settings()

# ---------------------------------------------------------------- 常量（原来那几行, 一个没删）
EDGE_TTS_DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"
WHISPER_MODEL = "base"
WHISPER_DEVICE = "cuda"
MUSE_TALK_MODEL_PATH = r"E:\ai_models\musetalk"
MUSE_TALK_DEVICE = "cuda"
FFMPEG_BIN = "ffmpeg"

# ===== [harden] 环境开关 + 水印 =====
# 🔒 原来这里另起一套 os.getenv('AI_DRAMA_ENV'), 跟上面 Settings.ENV 各管各的,
#    prod 那道 raise 读的是 environ、瞅不见 .env —— 现在统一以 settings 为准。
ENV = settings.ENV.lower()
DEV_TOKEN = settings.DEV_TOKEN
WATERMARK_TEXT = os.getenv("WM_TEXT", "AI生成 · {tenant} · 仅合规用途")
WATERMARK_TAG = os.getenv("WM_TAG", "aidrama-v1")

if settings.is_production:
    # 走到这儿说明 assert_production_ready 没拦住(比如被裸 import), 再钉一道
    if settings.MINIO_SECRET_KEY == "admin123":
        raise SystemExit("ENV=prod 还拿 admin123, 拒启")
    if settings.DEV_MODE or settings.PAY_MOCK_ENABLED:
        raise SystemExit("ENV=prod 还开着 DEV_MODE/PAY_MOCK_ENABLED, 拒启")

# 🔒 顺手把 socket 补上(INSTANCE_TAG 里用到, 你原文件是靠函数内 import 兜的, 这儿显式点)
import socket  # noqa: E402,F401
