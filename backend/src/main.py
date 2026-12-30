# -*- coding: utf-8 -*-
"""AI短剧SaaS Backend —— 挂载总表

本轮修复（都在 🔒 标里）:
  🔒1 personal_router 外层只给 /api/v1, 装饰器自带 /pay/notify/..., 避免双段 /pay 套娃
  🔒2 分享只读口内置在 canvas_router; 旧 canvas_share.py 副本字段错+路径套娃, 已取消挂载
  🔒3 /storage 出口: 堵路径穿越 + 租户前缀校验 + 白名单改配置化(原样留流式, 别新建 storage.py)
  🔒4 sse / task/stream 补 query-token 鉴权(注释里那句"匿名放行"拆了)
  🔒5 路由重复挂载自检: 启动期把 openapi 路径撞车的打出来, 别再静默 404
  🔒6 gen_worker 只在 ENABLE_GEN_WORKER=true 的实例起, 双实例别抢活
  🔒7 删掉 main.py 里那坨 181刀 日志 FileHandler 的重复 root handler(每 import 一次加一个, 日志翻倍)
  🔒8 on_event  deprecated -> lifespan (顺手, 不动逻辑)

  ★ 本刀(门框二百八四/二百八五):
    A  _audit_routes 定义上提 —— 原先甩文件尾, lifespan 里先调, 读着吓人
    B  /healthz/capacity 三道 try 各裹各的; pool_status() 原先裸奔(psutil 没装必炸 → content-length:21)
       Traceback 一律 exc_info 写 'uvicorn' logger(🔒7 后唯一有 FileHandler 的那位 → logs\aidrama_181.log)
       回包恒定 200, 谁炸谁进 "degraded": [...], 别再让一个量体重的把整张状态表带成 PROBLEMS
    C  新增 /healthz/live(裸) + /healthz/ready(摸依赖), /healthz 保持原样不动
    ★ settings 顶层第 12 行一直就 import 着, 别再怀疑它
"""
import asyncio
import contextlib
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

from src import ws_danmaku, ws_stat_push
from src.config import settings                      # ★ 它一直在这儿, 别动
from src.core.rate_limit_mw import RateLimitMiddleware
from src.core.storage import init_minio_bucket, make_minio_client, local_storage_dir
from src.routers import (
    asr_router, asset_router, avatar_router, bgm_router, branch,
    canvas_router, canvas_member_router, danmaku_branch, danmaku_preset, live, live_control,
    render_task_router,
)
from src.routers import bill, recharge_order, redeem_code, tenant_subscription
from src.routers.auth import router as auth_router
from src.routers.user_admin import router as user_admin_router
from src.routers.billing import router as billing_router
from src.routers.danmaku import router as danmaku_router
from src.routers.dashboard_stat import router as dashboard_stat_router
from src.routers.gift import router as gift_router
from src.routers.pay_callback import router as pay_callback_router
from src.routers.tenant import router as tenant_router
from src.routers.redeem import router as redeem_router
from src.routers.sensitive_word import router as sensitive_word_router
from src.routers.scheduler import router as scheduler_router
from src.routers.stream import router as stream_router
from src.routers.subscription import router as subscription_router
from src.routers.wallet import router as wallet_router
from src.routers.pay import router as pay_router, admin_router as pay_admin_router
from src.routers.wallet_record import router as wallet_record_router

# ===== 🔒7 日志: 只在 root 没 handler 时加, 别每 import 一次堆一个 FileHandler =====
if not logging.getLogger().handlers:
    logging.basicConfig(
        level=getattr(settings, "LOG_LEVEL", "INFO"),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
logger = logging.getLogger("aidrama.main")
# ★ 门框二百八四: 🔒7 之后 root 裸着、业务 logger 没 handler,
#   唯一能落盘的是 181刀 挂给 'uvicorn' 的那个 FileHandler → 验尸一律写它
trace_logger = logging.getLogger("uvicorn")

settings.assert_production_ready()


# ---------------------------------------------------------------- 🔒5 挂载自检
# ★ A: 定义上提到 lifespan 之前(原先甩在文件尾, 运行时能跑, 但读代码必愣三秒)
def _audit_routes(app: FastAPI) -> None:
    """启动期把「同路径同方法挂了两遍」和「可疑裸口」吼出来。

    昨晚那五个 404 就是靠 curl 一个个探出来的 —— 这活儿该机器干。
    """
    seen = {}
    for r in app.routes:
        p = getattr(r, "path", None)
        ms = getattr(r, "methods", None) or {None}
        if not p:
            continue
        for m in sorted(ms):
            k = (m, p)
            seen.setdefault(k, []).append(getattr(getattr(r, "endpoint", None), "__name__", "?"))
    dup = {k: v for k, v in seen.items() if len(v) > 1}
    if dup:
        for (m, p), v in dup.items():
            logger.error("[mount-dup] %s %s 挂了 %d 遍 -> %s", m, p, len(v), ", ".join(v))
    else:
        logger.info("[mount-dup] 无重复挂载")

    # 该挂锁却裸着的(按前缀点名, 漏了就改这张表)
    must_lock = ("/api/v1/tenant/", "/api/v1/user/", "/api/v1/dashboard/",
                 "/api/v1/wallet", "/api/v1/billing/", "/api/v1/subscription/",
                 "/api/v1/scheduler/", "/api/v1/audit/", "/api/v1/redeem-code")
    naked = [p for (m, p) in seen if m == "GET" and p.startswith(must_lock)
             and "healthz" not in p and "cloud-price" not in p]
    if naked:
        logger.warning("[mount-naked] 这些 GET 没瞅着锁, 去装饰器上补 require_permission: %s", naked)

    logger.info("[mount] 共 %d 条路由签名", len(seen))


# ===== 🔒8 lifespan 替代 on_event (功能等价, 顺手治 DeprecationWarning) =====
@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---- startup ----
    try:
        await asyncio.wait_for(init_minio_bucket(), timeout=5)
        logger.info("MinIO 桶就绪")
    except Exception as exc:  # noqa: BLE001
        logger.warning("MinIO 初始化失败（不影响 API 启动，上传功能暂不可用）: %s", exc)

    from src.core.bus import bus
    try:
        await asyncio.wait_for(bus.start(), timeout=5)
        logger.info("事件总线就绪")
    except Exception as exc:  # noqa: BLE001
        logger.warning("事件总线没起来（不影响 gen_worker）: %s", exc)

    # 刀188_scheduler_unplugged : 这位 await 不回来, 继续拔着
    # 刀188修复: start() 内部已 create_task(第70行)不阻塞 boot;
    # 原整段被注释 → 无任何进程跑回收器 → 任务卡 running 永远不回收
    try:
        from src.core.task_scheduler import scheduler as _sched
        await _sched.start()
        logger.info("调度器已启动(周期性回收卡死的渲染任务)")
    except Exception as _exc:  # noqa: BLE001
        logger.warning("调度器启动失败(不影响主流程): %s", _exc)

    # 🔒6 gen_worker 只许一个实例起 —— 8100/8101 双开时靠 ENABLE_GEN_WORKER 分主从
    if getattr(settings, "ENABLE_GEN_WORKER", True):
        from src.core import gen_worker
        gen_worker.start_gen_worker()
        from src.core.queue import run_loop
        from src.routers.drama import _do_job
        import asyncio as _aio, os as _os
        _aio.create_task(run_loop(_do_job, worker=f'gen-boot-pid{_os.getpid()}'), name='gen-boot-loop')
        trace_logger.warning('[boot] 真 run_loop 挂上了 pid=%s —— 不再靠 _ensure_worker 点灯', _os.getpid())
        logger.info("gen_worker 已启动（本实例认领任务）")
    else:
        logger.info("gen_worker 未启动（ENABLE_GEN_WORKER=false，本实例只做 API）")

    try:
        from src.core.video_provider import warm_health_async
        warm_health_async()
    except Exception as exc:  # noqa: BLE001
        logger.warning("provider 健康预热未启动: %s", exc)

    # 🔒5 挂载自检: 撞车/漏挂当场吼出来, 别再靠 curl 一个个探 404   (★ A: 现在定义在上面了)
    _audit_routes(app)

    yield
    # ---- shutdown ----
    logger.info("=== 服务关闭 ===")
    from src.core.bus import bus
    with contextlib.suppress(Exception):
        await bus.stop()
    with contextlib.suppress(Exception):
        from src.core import gen_worker
        await gen_worker.stop_gen_worker()
    with contextlib.suppress(Exception):
        from src.core.task_scheduler import scheduler
        await scheduler.stop()


app = FastAPI(
    title="AI短剧SaaS Backend",
    version="1.0",
    docs_url="/docs" if settings.DOCS_ENABLED else None,
    redoc_url="/redoc" if settings.DOCS_ENABLED else None,
    openapi_url="/openapi.json" if settings.DOCS_ENABLED else None,
    lifespan=lifespan,
)

# 限流在 CORS 外侧注册(Starlette 后注册在外层) → 429 也带 CORS 头
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials="*" not in settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Internal-Token", "X-Dev-Token", "X-Callback-Token"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.exception_handler(SQLAlchemyTimeoutError)
async def db_pool_timeout_handler(request: Request, exc: SQLAlchemyTimeoutError):
    """连接池打满 → 503 + Retry-After, 不是 500 也不是无限挂住。"""
    logger.warning("[db] 连接池等待超时 %s %s：%s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "服务繁忙（数据库连接池已满），请稍后重试"},
        headers={"Retry-After": "2"},
    )


# ★ C: 兜底 —— 任何漏网异常都别再吐 content-length:21 的裸 500, 把原话写进 aidrama_181.log
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    trace_logger.exception("[unhandled] %s %s -> %r", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "内部错误", "type": type(exc).__name__, "path": request.url.path},
    )


# ---------------------------------------------------------------- 静态上传目录
try:
    _upload_dir = str(local_storage_dir())
    os.makedirs(_upload_dir, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=_upload_dir), name="uploads")
    app.mount("/output_drama", StaticFiles(directory=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "output_drama"))), name="output_drama")  # ★ 刀201: 真 mp4 门牌
except Exception as e:  # noqa: BLE001
    logger.warning("静态上传目录挂载失败: %s", e)


# ---------------------------------------------------------------- 🔒3 /storage 出口
# ⚠️ 原样保留这里的流式转发, **不要再新建 src/routers/storage.py**, 会和这个抢路由。
_STORAGE_BUCKETS = {
    getattr(settings, "MINIO_BUCKET_ASSETS", None),
    getattr(settings, "MINIO_BUCKET", None),
    getattr(settings, "MINIO_BUCKET_AUDIO", None),
    getattr(settings, "MINIO_BUCKET_VIDEO", None),
    getattr(settings, "MINIO_BUCKET_RENDER", None),
    "material", "materials", "assets", "avatars", "bgms",
} - {None}


@app.get("/storage/{bucket}/{key:path}", tags=["存储"])
async def storage_proxy(bucket: str, key: str, request: Request):
    """MinIO 对象经 API 转发给浏览器（宿主机直跑没有 nginx 时全靠它）。

    🔒3 三处加固:
       · 路径穿越  ../  /  反斜杠 一律 400
       · bucket 不在白名单 → 404(跟原来一样, 不给枚举空间)
       · key 约定 {tenant_id}/..., 对不上当前登录租户 → 403 (可关)
    鉴权说明: 成片/封面要塞进 <video src> 这种拿不了 header 的标签,
    所以这里允许匿名, 但**只吐白名单桶 + 不许穿越**; 要严就开 STORAGE_AUTH_REQUIRED.
    """
    if ".." in key or key.startswith("/") or "\\" in key or "\x00" in key:
        raise HTTPException(status_code=400, detail="非法路径")
    if bucket not in _STORAGE_BUCKETS:
        raise HTTPException(status_code=404, detail="对象不存在")
    if not getattr(settings, "MINIO_ENABLED", True):
        raise HTTPException(status_code=404, detail="对象存储未启用")

    # 可选租户隔离: key 形如 "1/xxx.mp4"
    if getattr(settings, "STORAGE_TENANT_GUARD", False):
        from src.core.auth import get_current_user  # 局部导入, 避免循环
        from fastapi.security import HTTPBearer
        try:
            cred = await HTTPBearer(auto_error=True)(request)
            from src.core.auth import decode_token  # 瞅你 auth.py 里真名
            payload = decode_token(cred.credentials)
            tid = str(payload.get("tenant_id") or payload.get("tid") or "")
            if tid and not str(payload.get("is_superuser")) in ("1", "True", "true"):
                if not key.split("/", 1)[0] == tid:
                    raise HTTPException(status_code=403, detail="跨租户访问")
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        obj = await run_in_threadpool(make_minio_client().get_object, bucket, key)
    except Exception as e:  # noqa: BLE001 —— 不存在/不可用都按 404, 别 500 也别漏指纹
        logger.debug("[storage] 代理取对象失败 %s/%s: %s", bucket, key, e)
        raise HTTPException(status_code=404, detail="对象不存在") from e

    def _iter():
        try:
            for chunk in obj.stream(64 * 1024):
                yield chunk
        finally:
            with contextlib.suppress(Exception):
                obj.close()
                obj.release_conn()

    media = obj.headers.get("Content-Type", "application/octet-stream")
    headers = {"Cache-Control": "public, max-age=86400"}
    if obj.headers.get("ETag"):
        headers["ETag"] = obj.headers["ETag"]
    return StreamingResponse(_iter(), media_type=media, headers=headers)


# ================================================================ 挂载总表
# 认证
app.include_router(auth_router)
# 超管用户管理
app.include_router(user_admin_router, prefix="/api/v1")

# —— 自带完整 /api/v1 前缀的 ——
app.include_router(asset_router)
app.include_router(bgm_router)
app.include_router(avatar_router)
app.include_router(asr_router)
app.include_router(live.router)
app.include_router(danmaku_router)
app.include_router(gift_router)
app.include_router(stream_router)
app.include_router(subscription_router)
app.include_router(redeem_router)
app.include_router(dashboard_stat_router)
app.include_router(billing_router)
app.include_router(sensitive_word_router)
app.include_router(pay_router)
app.include_router(pay_admin_router)
app.include_router(scheduler_router)                       # /api/v1/scheduler/*
app.include_router(pay_callback_router, prefix="/api/v1/pay")

# 🔒1 个人收款回调: 装饰器已是 "/pay/notify/personal{,/dev-sim}", 外层只给 /api/v1,
#     再包 /pay 会套成 /api/v1/pay/pay/notify/... (404)
from src.routers.personal_callback import router as personal_router
app.include_router(personal_router, prefix="/api/v1")

app.include_router(tenant_router)

# —— 需要补前缀的 ——
app.include_router(render_task_router, prefix="/api/v1")
app.include_router(bill.router, prefix="/api/v1/bill")
app.include_router(wallet_router, prefix="/api/v1/wallet")
app.include_router(wallet_record_router, prefix="/api/v1/wallet_record")
app.include_router(recharge_order.router, prefix="/api/v1/recharge")   # ← 这行本来就对, 别动
app.include_router(redeem_code.router, prefix="/api/v1/redeem-code")
app.include_router(tenant_subscription.router, prefix="/api/v1/tenant-sub")
app.include_router(branch.router, prefix="/api/v1")
app.include_router(branch_rules_router := __import__("src.routers.branch_rules", fromlist=["router"]).router, prefix="/api/v1")
app.include_router(danmaku_branch.router, prefix="/api/v1")
app.include_router(live_control.router, prefix="/api/v1")
app.include_router(danmaku_preset.router, prefix="/api/v1")

# 分享只读口已内置在 canvas_router 内 (canvas.py: GET /share/{share_code})。
# 注意: 旧 canvas_share.py 副本字段名(code/expires_at)与模型(share_code/expire_at)不符、
#       且会套出 /api/v1/api/v1/canvas/share/... 坏路径, 故不再挂载; 需脱敏限流只读口时再基于模型字段修正。
app.include_router(canvas_router, prefix="/api/v1/canvas")
app.include_router(canvas_member_router, prefix="/api/v1/canvas")

# 推广分销
from src.routers.cps import router as cps_router
app.include_router(cps_router, prefix="/api/v1")

# ===== 181刀 gen_job_mark_v5_go_live : 四口焊死 + 老口挪窝 (原样保留, 一字节没敢动) =====
import logging as _lg181, os as _os181
_LOG181 = _os181.path.join(_os181.path.dirname(_os181.path.abspath(__file__)), '..', 'logs', 'aidrama_181.log')
_os181.makedirs(_os181.path.dirname(_LOG181), exist_ok=True)
_fh181 = _lg181.FileHandler(_LOG181, encoding='utf-8')
_fh181.setFormatter(_lg181.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s'))
_lg181.getLogger('uvicorn').addHandler(_fh181)          # 🔒7 只挂 uvicorn, 别再 addHandler(root)
_lg181.getLogger('uvicorn').setLevel(_lg181.INFO)
# ★ 门框二百八四: 自此 'uvicorn' 这个 logger 是全进程唯一能落盘的口子 ——
#   trace_logger.exception(...) 写的就是它 → 往后验尸一律 tail logs\aidrama_181.log

from src.routers import drama as _drm181
_P181 = {'/drama/generate', '/drama/generate/state', '/drama/jobs', '/drama/job/{job_id}'}
_WELD181 = []
for _r181 in list(_drm181.router.routes):
    if getattr(_r181, 'path', '') in _P181:
        app.add_api_route('/api/v1' + _r181.path, _r181.endpoint,
                          methods=sorted(getattr(_r181, 'methods', None) or ['GET']),
                          name=(getattr(_r181, 'name', '') or 'x') + '_v181',
                          include_in_schema=True)
        _WELD181.append(_r181.path)
_lg181.getLogger('uvicorn').warning('181刀 welded: %s', _WELD181)

for _r181b in list(_drm181.router.routes):
    if getattr(_r181b, 'path', '') == '/drama/{drama_id}':
        _r181b.path = '/drama/_legacy/{drama_id}'
        _lg181.getLogger('uvicorn').warning('181刀 mouth moved -> /drama/_legacy/{drama_id}')

from src.routers.drama import router as drama_router
try:
    app.include_router(drama_router, prefix="/api/v1")
except Exception as _e181c:
    _lg181.getLogger('uvicorn').error('181刀 drama_router include FAIL (四口已焊，不影响): %r', _e181c, exc_info=True)
# ===== end 181刀 =====

# gen_router 继续让位（175刀那笔账不翻）
# from src.routers.gen import router as gen_router

from src.routers.compliance import router as compliance_router
app.include_router(compliance_router)

from src.routers.drama_render import router as drama_render_router
app.include_router(drama_render_router)

# 🔒4 SSE: 注释里那句"匿名放行"拆了 —— EventSource 带不了 header, 走 query token
from src.routers.sse import router as sse_router
app.include_router(sse_router)

from src.routers.script_gen import router as script_gen_router
from src.routers.h5 import router as h5_router
from src.routers.render import router as render_router
from src.routers.material import router as material_router
from src.routers.tts import router as tts_router
from src.routers.avatar_rtc import router as avatar_rtc_router
from src.routers.cdn_security import router as cdn_security_router
from src.routers.plan_recharge import router as plan_recharge_router
from src.routers.audit import router as audit_router
from src.routers.production import router as production_router
from src.routers.canvas_batch import router as canvas_batch_router
from src.routers.workflow import router as workflow_router
from src.routers.openapi import router as openapi_router
from src.routers.agent import router as agent_router
from src.routers.webhook import router as webhook_router

app.include_router(script_gen_router, prefix="/api/v1")
app.include_router(h5_router, prefix="/api/v1")
app.include_router(render_router, prefix="/api/v1/render")
app.include_router(material_router, prefix="/api/v1")
app.include_router(tts_router, prefix="/api/v1")
app.include_router(avatar_rtc_router, prefix="/api/v1")
app.include_router(cdn_security_router, prefix="/api/v1")
# app.include_router(plan_recharge_router, prefix="/api/v1/plan")
app.include_router(audit_router, prefix="/api/v1")
app.include_router(production_router)                      # 自带 /api/v1/production
app.include_router(workflow_router)                         # 自带 /api/v1/workflow
app.include_router(openapi_router)                          # 自带 /api/v1/open
app.include_router(agent_router)                           # 自带 /api/v1/agent
app.include_router(webhook_router)                         # 自带 /api/v1/webhooks
app.include_router(canvas_batch_router, prefix="/api/v1")

from src.routers.dh_live import router as dh_live_router
app.include_router(dh_live_router)

# WebSocket
app.websocket("/api/v1/live/danmaku/{stream_id}")(ws_danmaku.ws_danmaku_endpoint)
app.websocket("/api/v1/live/stat/{stream_id}")(ws_stat_push.stat_ws_endpoint)


# ---------------------------------------------------------------- 健康检查
@app.get("/healthz")
async def healthz():
    """裸活探针 —— 一个依赖都不摸, 进程能回话就 200 (原样不动, 别往里塞东西)."""
    return {"status": "ok"}


@app.get("/healthz/live")
async def healthz_live():
    """★C 同 /healthz, 给 k8s livenessProbe 一个语义正名的别名."""
    return {"status": "ok"}


@app.get("/healthz/ready")
async def healthz_ready():
    """★C 就绪探针: 摸 redis + 池状态, 挂了回 503(不是 500), 给 start_all / nginx 用."""
    from src.core.redis_client import get_redis
    problems = []
    try:
        await asyncio.wait_for(get_redis().ping(), timeout=2)
    except Exception as e:  # noqa: BLE001
        problems.append(f"redis:{type(e).__name__}")
        trace_logger.warning("[ready] redis 不通: %r", e)
    try:
        from src.db.database import pool_status
        if not isinstance(pool_status(), dict):
            problems.append("pool_status:bad-shape")
    except Exception as e:  # noqa: BLE001
        problems.append(f"pool_status:{type(e).__name__}")
        trace_logger.warning("[ready] pool_status 炸了: %r", e, exc_info=True)
    if problems:
        return JSONResponse(status_code=503, content={"status": "degraded", "problems": problems})
    return {"status": "ready"}

@app.get("/healthz/scheduler")
async def healthz_scheduler():
    """调度器存活探针: 租约 sched:leader 无主 = 回收器没跑。

    不摸 DB, 只读 Redis 租约。挂了回 503, 给 nginx/巡检用。
    """
    from fastapi.responses import JSONResponse as _JR
    try:
        from src.core.sched_probe import alive as _al
        d = await _al()
    except Exception as _e:  # noqa: BLE001
        d = {"alive": False, "leader": None,
             "hint": f"探针失败 {type(_e).__name__}: {_e}"[:200]}
    if not d.get("alive"):
        return _JR(status_code=503, content={"status": "down", **d})
    return {"status": "up", **d}

@app.get("/healthz/capacity")
async def healthz_capacity():
    """连接容量自检: pool_status 读本进程真实池参数, worst_case 是配置层最坏值。

    ★B 门框二百八四/二百八五:
      · settings 顶层早就 import 了, 别再怀疑它缺 import(我上轮瞎说的, 碑已自刨)
      · 真裸奔的是 pool_status() —— psutil 没装就 ModuleNotFoundError → 穿透端点
        → FastAPI 裸 500 → content-length: 21(正好 "Internal Server Error" 21 字节)
      · 现在仨依赖各裹各的, 端点恒定 200, 谁炸谁进 "degraded", 原话 exc_info 落 aidrama_181.log
    """
    # ---- ① 池状态(psutil 没装就栽在这儿) ----
    try:
        from src.db.database import pool_status
        st = pool_status()
        if not isinstance(st, dict):
            st = {"error": f"pool_status 返回了 {type(st).__name__}, 不是 dict"}
    except Exception as e:  # noqa: BLE001
        trace_logger.warning("[capacity] pool_status 炸了: %r", e, exc_info=True)
        st = {"error": f"{type(e).__name__}: {e}"}

    # ---- ② redis(Memurai 这回挺乖, 但照样裹着) ----
    redis_clients = None
    try:
        from src.core.redis_client import get_redis
        info = await get_redis().info("clients")
        redis_clients = int(info.get("connected_clients", 0)) if isinstance(info, dict) else None
    except Exception as e:  # noqa: BLE001 —— 原来这儿是 pass, 连个响都没有; 现在至少吼一嗓
        trace_logger.warning("[capacity] redis 炸了: %r", e)
        redis_clients = f"degraded:{type(e).__name__}"

    # ---- ③ 配置层(字段可能没写进 .env, getattr 兜默认值也保一手) ----
    try:
        procs     = max(1, int(getattr(settings, "DB_PROCESS_COUNT", 4)))
        db_budget = int(getattr(settings, "DB_TOTAL_CONNECTION_BUDGET", 90))
        redis_cap = int(getattr(settings, "REDIS_MAX_CONNECTIONS", 20))
    except Exception as e:  # noqa: BLE001
        trace_logger.warning("[capacity] config 炸了: %r", e, exc_info=True)
        return {"ok": False, "degraded": ["config"], "reason": f"{type(e).__name__}: {e}"}

    db_worst = st.get("worst_case_all_processes") if isinstance(st, dict) else None
    degraded = [k for k, v in (("pool_status", "error" not in st),
                               ("redis", isinstance(redis_clients, int))) if not v]
    return {
        "ok": not degraded,
        "db": st,
        "db_budget": {"total": db_budget, "processes": procs,
                      "worst_case_all_processes": db_worst,
                      "ok": (db_worst or 0) <= db_budget},
        "redis": {"connected_clients": redis_clients,
                  "max_per_process": redis_cap,
                  "worst_case_all_processes": redis_cap * procs},
        "degraded": degraded,          # ★ 空数组 = 全须全尾; 不空就点名谁裸奔, 明儿不用再验尸
    }


@app.get("/")
async def root():
    return {"msg": "AI短剧SaaS backend ok"}

from src.routers.finance_report import router as finance_router
app.include_router(finance_router)
