import logging
"""
观众端短剧内容 + 解锁（uniapp 观众端依赖的接口）

观众端：
GET  /api/v1/drama/list        剧目列表（分页，status 过滤，游客可读、CDN 可缓存）
GET  /api/v1/drama/{id}        剧目详情（游客可读、不含成片地址）
GET  /api/v1/drama/{id}/state  单集解锁状态（需登录，private）
GET  /api/v1/drama/{id}/play-url 签发播放地址（需登录，private）
GET  /api/v1/pay/entitlements  全量解锁包（启动时取一次，端侧缓存）
GET  /api/v1/pay/owned         当前用户已解锁的剧目 id 列表
GET  /api/v1/pay/purchases     我的已购
POST /api/v1/pay/create        { drama_id } 用钱包余额解锁剧目

后台管理（Web 控制台）：
GET    /api/v1/drama-admin/list          全量列表（含草稿/下线，支持关键词）
POST   /api/v1/drama-admin               新建剧目
PUT    /api/v1/drama-admin/{id}          编辑剧目
DELETE /api/v1/drama-admin/{id}          删除剧目
POST   /api/v1/drama-admin/{id}/status   上架/下架（body: { status })
"""
import asyncio
import os
import hashlib
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Header
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.auth import get_current_user
from src.core.cache import bump_namespace, cached_json, extend_cache
from src.core.hotspot import note_hit, threshold as hotspot_threshold
from src.core.http_cache import etag_json
from src.core.play_url import sign_play_url
from src.config import settings
from src.core.money import D, q2, to_float
from src.core.wallet_service import apply_wallet, InsufficientBalanceError
from src.db.database import AsyncSessionLocal
from src.core.queue import (GenJob, enqueue, get_job, job_public, run_loop,
                            hash_script, set_stage, finish, fail)
from src.models.drama import Drama, DramaPurchase
from src.models.wallet import Wallet
from src.schemas.drama import (
    DramaAdminCreate,
    DramaAdminOut,
    DramaAdminUpdate,
    DramaOut,
    PayCreateReq,
    PayCreateOut,
    StatusUpdate,
)

router = APIRouter()
# ★★ 门框167/169: ScriptStudio.vue:57 要的那条 —— 顶格! 别缩进进函数里
@router.get("/drama/script/template")
async def drama_script_template():
    return {"title": "深夜食堂不打烊", "shots": [
        {"role":"旁白","win":"Microsoft Kangkang","text":"凌晨一点，光谷的写字楼灭了一半的灯。"},
        {"role":"老板","win":"Microsoft Kangkang","text":"吃了没？锅仔刚滚，藕夹现炸的，坐。"},
        {"role":"加班女","win":"Microsoft Huihui","text":"改第七版了……老板，你们这儿几点关门？"},
        {"role":"老板","win":"Microsoft Kangkang","text":"关门？我这灯，就是给改第七版的人留的。"},
    ]}


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

def _to_out(d: Drama, include_video: bool = False) -> dict:
    """观众端剧目投影。

    ⚠️ 默认 **不带成片地址**：这两个接口要对游客开放以让 CDN 边缘缓存，
    一旦把 `final_video_url` 放进去，等于向全网公开所有成片直链（付费剧直接白送）。
    只有已经解锁的用户才能通过 `/drama/{id}/play-url` 拿到签名地址。
    """
    out = {
        "id": d.id,
        "title": d.title,
        "cover": d.cover,
        "desc": d.description,          # 前端读 desc / description，两者都兼容
        "description": d.description,
        "price": to_float(d.price),
        "free_preview_sec": int(d.free_preview_sec or 0),
        "status": d.status,
        # 合规标识：AI 生成内容需对观众明示（《微短剧发展管理办法》要求）
        "ai_generated": bool(d.ai_generated) if d.ai_generated is not None else True,
        # AI 标识文案允许显式置空（关闭 AI 标识时前端会传 null）
        "ai_label_text": ((d.ai_label_text or "本剧由AI生成") if d.ai_generated is not False else None),
        "filing_no": d.filing_no,
    }
    if include_video:
        # 仅供内部/后台使用，绝不用于对游客开放的缓存响应
        out["final_video_url"] = d.final_video_url
        out["video_url"] = d.final_video_url
    return out

@router.get("/drama/list")
async def drama_list(
    request: Request,
    status: str = Query("published"),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """剧目列表：**游客可读**，响应与用户无关，因此可以整段交给 CDN 边缘缓存。

    缓存分层：
      1. CDN 边缘（s-maxage=60 + stale-while-revalidate=300）→ 挡掉绝大部分请求
      2. Redis（READ_CACHE_TTL）→ 挡掉回源后的重复查询
      3. PostgreSQL → 只承担真正的 miss
    """
    cache_key = f"list:{status}:{page}:{size}"

    async def _load():
        stmt = select(Drama)
        if status:
            stmt = stmt.where(Drama.status == status)
        total = None
        if settings.DRAMA_LIST_WITH_TOTAL:
            total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        res = await db.execute(
            stmt.order_by(Drama.sort.desc(), Drama.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        items = res.scalars().all()
        payload = {"list": [_to_out(d) for d in items], "total": int(total or 0), "page": page, "size": size}
        return payload

    payload = await cached_json("drama", cache_key, _load, ttl=settings.READ_CACHE_TTL)
    return etag_json(
        payload,
        request,
        max_age=settings.READ_CACHE_TTL,
        s_maxage=settings.CDN_LIST_S_MAXAGE,
        swr=300,
        private=False,
    )

@router.get("/drama/{drama_id}")
async def drama_detail(
    drama_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """剧目详情：**游客可读**，不含成片地址、不含 owned（用户态数据见 `/drama/{id}/state`）。

    只返回已上架（status=published）的剧目：接口对游客开放后，不能让下架/草稿剧目
    通过 id 被枚举到。后台编辑走 `/drama-admin/*`，不受影响。
    """

    async def _load():
        d = await db.scalar(
            select(Drama).where(Drama.id == drama_id, Drama.status == "published")
        )
        if not d:
            return None
        return _to_out(d)

    # 热点降级：命中热点的剧目把快照 TTL 拉长并续期，DB 回源从 2 次/分钟降到 0.1 次/分钟
    hot = False
    ttl = settings.READ_CACHE_TTL
    if getattr(settings, "HOTSPOT_ENABLED", True):
        cnt = await note_hit("drama", str(drama_id))
        hot = cnt > hotspot_threshold()
        if hot:
            ttl = settings.HOTSPOT_CACHE_TTL
            await extend_cache("drama", f"detail:{drama_id}", ttl)

    out = await cached_json("drama", f"detail:{drama_id}", _load, ttl=ttl)
    if not out:
        # 404 明确禁止缓存，否则 CDN 可能把「不存在」缓存住，剧目上架后仍然 404
        raise HTTPException(
            status_code=404, detail="剧目不存在或未上架", headers={"Cache-Control": "no-store"}
        )

    resp = etag_json(
        out,
        request,
        max_age=settings.READ_CACHE_TTL,
        s_maxage=settings.CDN_DETAIL_S_MAXAGE,
        swr=600,
        private=False,
    )
    if hot:
        resp.headers["X-Hotspot"] = "1"
    return resp

# ==============================================================
# ★ gen_job_mark : local queue endpoints
#   MUST stay above /drama/{drama_id} or int_parsing eats it
# ==============================================================
_WORKER_STARTED = False


def _ensure_worker():
    global _WORKER_STARTED
    if _WORKER_STARTED:
        return
    _WORKER_STARTED = True
    asyncio.create_task(run_loop(_do_job, worker=f'gen-boot-pid{os.getpid()}'), name='gen-loop')
    print(f'[queue] worker up pid={os.getpid()}')
    logging.getLogger('src.routers.drama').warning('[queue] worker up pid=%s (真run_loop)', os.getpid())


async def _do_job(job, db: AsyncSession):
    p = job.payload or {}
    title = (p.get('title') or 'untitled').strip()
    shots = p.get('shots') or []
    ep = job.episode_id or 1
    await set_stage(db, job, 'shotting', 1, f'shoot {title} . {len(shots)} shots . job {job.id[:8]}')
    # 落片规范：output_drama/<job_id>/ 目录，库内只存 url+sha256+size
    out_dir = os.path.join('output_drama', job.id)
    os.makedirs(out_dir, exist_ok=True)
    total = 0.0
    for i, s in enumerate(shots):
        txt = (s.get('text') or '').strip()
        await set_stage(db, job, 'shotting', int((i+1)/max(len(shots),1)*85),
            f'shot {i+1}/{len(shots)} . {txt[:20]}')
        total += float(s.get('dur') or max(2.0, len(txt)/4.2))
        await asyncio.sleep(0.05)
    from sqlalchemy import text as _T
    from src.infer.ffmpeg_merge import concat_videos, probe
    _ep = job.episode_id or (job.payload or {}).get("episode")
    _rows = (await db.execute(
        _T("SELECT seq, output_url FROM prod_shot WHERE episode = :e AND output_url IS NOT NULL AND output_url <> '' AND COALESCE(status,'') IN ('ready','approved') ORDER BY seq, take_no, id DESC  /* __SHOTQ_V1__ */"),
        {"e": _ep})).all()
    if not _rows:
        await set_stage(db, job, "concat", 92, "episode=" + str(_ep) + " 一只崽都没有, 先去出镜")
        raise RuntimeError("no prod_shot for episode=" + str(_ep))
    await set_stage(db, job, "concat", 94, "got " + str(len(_rows)) + " shots, welding")
    _BE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from src.core.paths import resolve_artifact
    _clips = []
    from src.infer import ffmpeg_merge as _fm          # __TTS_PATCH_V1__
    _dlg_by_seq = {}   # __SCRIPT_DLG_V1__
    _dlg_voice = {}
    try:
        _pl = job.payload or {}
        _script = (_pl.get("script") or "").strip()
        if _script:
            from src.core.script_parse import parse_script, align_lines_to_shots
            _chars = {c.get("name"): c.get("voice")
                      for c in (_pl.get("characters") or []) if c.get("name")}
            _al = align_lines_to_shots(parse_script(_script), max(1, len(_rows)))
            for _q, _d in _al.items():
                _dlg_by_seq[int(_q)] = (_d.get("line") or "").strip()
                _v = _chars.get(_d.get("speaker"))
                if _v:
                    _dlg_voice[int(_q)] = _v
        else:
            for _s in (_pl.get("shots") or []):
                try:
                    _dlg_by_seq[int(_s.get("seq") or 0)] = (_s.get("text") or "").strip()
                except (TypeError, ValueError):
                    pass
            if not _dlg_by_seq:
                for _i0, _s0 in enumerate((_pl.get("shots") or []), 1):
                    _t0 = (_s0.get("text") or "").strip()
                    if _t0:
                        _dlg_by_seq[_i0] = _t0
    except Exception:
        _dlg_by_seq = {}
        for _s in ((job.payload or {}).get("shots") or []):
            try:
                _dlg_by_seq[int(_s.get("seq") or 0)] = (_s.get("text") or "").strip()
            except (TypeError, ValueError):
                pass
    for (_sq, _u) in _rows:
        _hit = resolve_artifact(str(_u))
        if _hit:
            _txt = _dlg_by_seq.get(int(_sq or 0), "")
            logging.getLogger(__name__).info("[配音] seq=%s text=%r hit=%s", _sq, (_txt or "")[:30], _hit)
            if _txt:
                _tv = _dlg_voice.get(int(_sq or 0))
                if _tv:
                    try:
                        _fm.set_clip_text_voice(_hit, _txt, _tv)
                    except Exception:
                        _fm.set_clip_text(_hit, _txt)
                else:
                    _fm.set_clip_text(_hit, _txt)
                try:   # __DLG_PERSIST_V1__ 台词落库
                    from src.models.production import ProdShot as _PS
                    _rid = int(_u) if str(_u).isdigit() else None
                    if _rid:
                        _row = await db.get(_PS, _rid)
                        if _row is not None and not (_row.dialogue or "").strip():
                            _row.dialogue = _txt
                            await db.commit()
                except Exception as _e:
                    logging.getLogger(__name__).warning("[配音]台词落库失败: %s", _e)  # __DLG_FIX_LG_V1__
            _clips.append(_hit)
        else:
            await set_stage(db, job, "concat", 94, "  x 缺片 " + str(_u))
    if not _clips:
        raise RuntimeError("episode=" + str(_ep) + " 的 output_url 全是幽灵, 盘上一个都没有")
    _outdir = os.path.join("output_drama", job.id)
    os.makedirs(_outdir, exist_ok=True)
    _final = os.path.join(_outdir, "drama_ep" + format(int(_ep), "02d") + "_" + job.id[:8] + ".mp4")
    await asyncio.get_event_loop().run_in_executor(None, concat_videos, _clips, _final)
    _size = os.path.getsize(_final)
    try:
        _dur = round(sum(float(probe(c).get("duration") or 0.0) for c in _clips), 2)
    except Exception:
        _dur = round(total, 2)
    _url = "/output_drama/" + os.path.relpath(_final, os.path.join(_BE, "output_drama")).replace("\\", "/")
    await set_stage(db, job, "done", 100, "real mp4 welded " + str(_size) + "B")
    # __SETTLE_V1__ # __SETTLE_FIX_V1__ # __TID0_ALIGN_V1__ 结算: 实际时长(_dur秒) vs 预扣, 多退少补; 异常不影响出片
    _billing = {"cost_cny": 0.0, "provider_chain": "gen_job-queue|prod_shot.concat_videos"}
    try:
        from src.core.billing import settle_render_minutes, _seconds as _bsec
        _pl = job.payload or {}
        _tid = int(_pl.get('tenant_id') or 0)
        _est = float(_pl.get('est_minutes') or 0)
        _tk = _pl.get('billing_task_id') or job.id
        if _tid is not None:
            _am = max(0.05, round(_bsec(_dur)/60.0, 2))
            try:
                # settle签名(tenant_id,task_id,actual_minutes,remark); 内部查预扣算差额+写render/adjust流水
                await settle_render_minutes(_tid, _tk, _am,
                                            f"短剧生成结算：实际{_am}min(预扣{_est}min)")
            except Exception as _se:
                logging.getLogger(__name__).warning("[计费]settle失败 tid=%s task=%s: %s", _tid, _tk, _se)
            _billing = {"tenant_id": _tid, "est_minutes": _est,
                        "actual_minutes": _am,
                        "provider_chain": "gen_job-queue|prod_shot.concat_videos"}
    except Exception:
        pass
    await finish(db, job, {
        "ok": True,
        "job_id": job.id,
        "episode_id": _ep,
        "title": title,
        "shots": len(_clips),
        "duration": _dur,
        "url": _url,
        "final_video_url": _url,
        "out_dir": _outdir,
        "billing": _billing,   # __SETTLE_V1__
    })


@router.post('/drama/generate')
async def drama_generate(body: dict,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    idem: str | None = Header(default=None, alias='X-Idem-Key')):
    title = (body.get('title') or 'untitled').strip()
    shots = [s for s in (body.get('shots') or []) if (s.get('text') or '').strip()]
    ep = int(body.get('episode') or 1)
    script = (body.get('script') or '').strip()
    characters = body.get('characters') or []
    if not shots and not script:
        raise HTTPException(400, 'need at least one shot or script')
    _ensure_worker()
    h = hash_script(title, shots, ep)
    # __TENANT_QUOTA_V1__ 租户隔离+配额预扣(照抄drama_render.py两段式)
    try:
        from src.core.billing import tenant_of, reserve_render_minutes, QuotaError
        _tid = int(tenant_of(user))   # tid=0即DEFAULT_TENANT_ID(全员住0), 合法计费租户, 对齐production.py:203
    except Exception:
        _tid = 0
    _nshots = max(1, len(shots))
    _est_min = max(0.05, round(_nshots * 0.05, 2))   # 对齐production:0.05分钟/镜, tid=0即DEFAULT_TENANT_ID
    job = await enqueue(db, episode_id=ep, script_hash=h,
        payload={'title': title, 'shots': shots, 'episode': ep,
                 'script': script, 'characters': characters,
                 'tenant_id': _tid, 'est_minutes': _est_min,
                 'billing_task_id': None}, idem_key=idem)
    # 预扣: 额度不足→job标failed+400 (不留悬空queued)
    if _tid is not None:
        try:
            await reserve_render_minutes(_tid, job.id, _est_min,
                                         f"短剧生成预扣：{title[:40]} ({_nshots}镜)")
            job.payload = dict(job.payload or {}); job.payload['billing_task_id'] = job.id
            await db.commit()
        except QuotaError as exc:
            job.stage = 'failed'; job.err = str(exc)
            await db.commit()
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception:
            pass   # 计费异常不阻断生成(降级放行)
    return {'ok': True, 'queued': True, 'job_id': job.id, 'stage': job.stage,
        'msg': f'queued . {len(shots)} shots . job {job.id[:8]} . tenant={_tid} est={_est_min}min'}


@router.get('/drama/generate/state')
async def drama_generate_state(job_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user)):
    if job_id:
        j = await get_job(db, job_id)
    else:
        j = (await db.execute(select(GenJob).order_by(GenJob.created_at.desc()).limit(1))).scalars().first()
    if j is None:
        return {'ok': False, 'running': False, 'stage': 'idle', 'progress': 0,
            'log': [], 'result': None, 'err': None, 'msg': 'no job yet'}
    return await job_public(j)


@router.get('/drama/jobs')
async def drama_jobs(limit: int = 20,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user)):
    rows = (await db.execute(select(GenJob).order_by(GenJob.created_at.desc()).limit(min(limit, 100)))).scalars().all()
    return {'ok': True, 'items': [await job_public(r) for r in rows]}


@router.get('/drama/job/{job_id}')
async def drama_job(job_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user)):
    j = await get_job(db, job_id)
    if j is None:
        raise HTTPException(404, 'no such job')
    return await job_public(j)


# ============================================================== end gen_job_mark
@router.get("/drama/{drama_id}/state")
async def drama_state(
    drama_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """用户态：当前用户对该剧的解锁状态。

    和详情拆开的原因：owned 与用户强相关，一旦混进详情响应，详情就不能被 CDN 缓存
    （Vary: Authorization 会让每个用户各缓存一份，等于没缓存）。拆分后
    详情走边缘缓存，这里只有一条按 (user_id, drama_id) 复合索引的查询。
    """
    d = await db.scalar(select(Drama).where(Drama.id == drama_id))
    if not d:
        raise HTTPException(
            status_code=404, detail="剧目不存在", headers={"Cache-Control": "no-store"}
        )

    # 与 play-url 共用同一个缓存键，两个接口重复访问同一部剧只查一次库
    async def _owned():
        row = await db.scalar(
            select(DramaPurchase.id).where(
                DramaPurchase.user_id == int(user.id), DramaPurchase.drama_id == drama_id
            )
        )
        return {"owned": bool(row) or q2(d.price) <= 0}

    owns = await cached_json("owned", f"own:{int(user.id)}:{drama_id}", _owned, ttl=60)
    payload = {
        "drama_id": drama_id,
        "owned": bool(owns.get("owned")),
        "price": to_float(d.price),
        "free_preview_sec": int(d.free_preview_sec or 0),
        "ai_generated": bool(d.ai_generated) if d.ai_generated is not None else True,
    }
    # 用户态：只允许端侧短缓存，不允许共享缓存
    return etag_json(payload, request, max_age=10, swr=0, private=True)

@router.get("/drama/{drama_id}/play-url")
async def drama_play_url(
    drama_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """签发可播放地址（客户端拿它直接拉字节流，不再经过应用）。

    为什么单独一个接口：播放地址是短时效凭证，不能跟着剧目详情一起被长期缓存；
    详情接口是公开可缓存的，里面不含任何成片地址，这里才做鉴权 + 签发。
    响应带 `private`，绝不进 CDN 共享缓存。
    """

    async def _load():
        d = await db.scalar(
            select(Drama).where(Drama.id == drama_id, Drama.status == "published")
        )
        if not d:
            return None
        return {
            "raw": d.final_video_url,
            "title": d.title,
            "price": to_float(d.price),
            "free_preview_sec": int(d.free_preview_sec or 0),
        }

    # 只缓存「原始地址」这类低频变更信息；签名每次现算（本地计算，微秒级）
    info = await cached_json("drama", f"play:{drama_id}", _load, ttl=60)
    if not info:
        raise HTTPException(
            status_code=404, detail="剧目不存在或未上架", headers={"Cache-Control": "no-store"}
        )

    # 解锁判定缓存 60s：一次 Redis 往返代替一次 DB 查询。
    # 购买成功后 `pay_create` 会 bump "owned" 命名空间，所以不会出现「刚买完还是未解锁」。
    async def _owned():
        row = await db.scalar(
            select(DramaPurchase.id).where(
                DramaPurchase.user_id == int(user.id), DramaPurchase.drama_id == drama_id
            )
        )
        return {"owned": bool(row) or q2(D(info["price"])) <= 0}

    owns = await cached_json("owned", f"own:{int(user.id)}:{drama_id}", _owned, ttl=60)
    owned_bool = bool(owns.get("owned"))

    if settings.PLAY_URL_REQUIRE_OWNED and not owned_bool:
        raise HTTPException(
            status_code=403,
            detail="该剧需先解锁才能获取播放地址",
            headers={"Cache-Control": "no-store"},
        )

    # 签名结果缓存：短剧用户会反复进同一部剧，重复签发没必要。
    # key 带 (用户, 剧目, 原始地址, CDN 配置) 指纹；TTL 比签名有效期短 5 分钟，
    # 保证返回出去的地址至少还剩 5 分钟可用。
    raw_sig = hashlib.md5((info["raw"] or "").encode("utf-8")).hexdigest()[:8]
    cfg_tag = f"{int(bool(settings.CDN_ENABLED))}:{settings.CDN_BASE_URL or '-'}"
    cfg_sig = hashlib.md5(cfg_tag.encode("utf-8")).hexdigest()[:6]
    sign_ttl = max(60, int(settings.PLAY_URL_EXPIRE) - 300)

    async def _sign():
        # 预签名/探测对象存储是阻塞调用，丢到线程池，避免拖住事件循环
        return await asyncio.to_thread(sign_play_url, info["raw"], settings.PLAY_URL_EXPIRE)

    signed = await cached_json(
        "playurl", f"u{int(user.id)}:d{drama_id}:{raw_sig}:{cfg_sig}", _sign, ttl=sign_ttl
    )

    payload = {
        "drama_id": drama_id,
        "title": info["title"],
        "owned": owned_bool,
        "free_preview_sec": info["free_preview_sec"],
        "mode": signed["mode"],
        "url": signed["url"],
        "expires_in": signed["expires_in"],
    }
    return etag_json(payload, request, max_age=60, private=True)

@router.get("/pay/entitlements")
async def pay_entitlements(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """一次性返回当前用户的全部解锁状态包。

    为什么要有这个接口：`/drama/{id}/state` 是「一集一次」的请求，如果详情页
    5 万 QPS，它就跟着 5 万 QPS，而且完全不可缓存。改成启动时取一次全量包、
    端侧缓存，单集判断就变成纯本地操作，服务端压力降到「每用户每天几次」。

    响应带 private + max-age=300：允许 App 端长缓存，购买后由客户端主动刷新。
    """
    uid = int(user.id)

    async def _load():
        rows = await db.execute(
            select(DramaPurchase.drama_id).where(DramaPurchase.user_id == uid)
        )
        purchased = {int(x) for x in rows.scalars().all()}
        free_res = await db.execute(
            select(Drama.id).where(Drama.status == "published", Drama.price <= 0)
        )
        free_ids = {int(x) for x in free_res.scalars().all()}
        return {
            "user_id": uid,
            "username": user.username,
            "owned_drama_ids": sorted(purchased | free_ids),
            "purchased_drama_ids": sorted(purchased),
            "free_drama_ids": sorted(free_ids),
        }

    # Redis 60s：同一用户的多个设备/多次启动共用一份
    payload = await cached_json("owned", f"ent:{uid}", _load, ttl=60)
    return etag_json(payload, request, max_age=300, swr=600, private=True)

@router.get("/pay/owned")
async def pay_owned(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    res = await db.execute(
        select(DramaPurchase.drama_id).where(DramaPurchase.user_id == user.id)
    )
    return [int(x) for x in res.scalars().all()]

@router.get("/pay/purchases")
async def pay_purchases(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    """我的已购：返回当前用户解锁过的剧目，按解锁时间倒序，最多 200 条。"""
    rows = await db.execute(
        select(DramaPurchase, Drama)
        .join(Drama, Drama.id == DramaPurchase.drama_id, isouter=True)
        .where(DramaPurchase.user_id == int(user.id))
        .order_by(DramaPurchase.created_at.desc())
        .limit(200)
    )
    items = []
    for purchase, drama in rows.all():
        items.append({
            "drama_id": purchase.drama_id,
            "title": (drama.title if drama else f"剧目 {purchase.drama_id}"),
            "cover": (drama.cover if drama else None),
            "amount": to_float(purchase.amount),
            "order_no": purchase.order_no,
            "created_at": purchase.created_at.isoformat() if purchase.created_at else None,
        })
    return items

@router.post("/pay/create", response_model=PayCreateOut)
async def pay_create(
    data: PayCreateReq,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    drama = await db.scalar(select(Drama).where(Drama.id == data.drama_id))
    if not drama:
        raise HTTPException(status_code=404, detail="剧目不存在")

    tenant_id = int(getattr(user, "tenant_id", 0) or 0)
    user_id = int(user.id)
# __DBG_REMOVED__
# __DBG_REMOVED__

    # 已解锁直接返回，不重复扣款
    existing = await db.scalar(
        select(DramaPurchase).where(
            DramaPurchase.user_id == user_id, DramaPurchase.drama_id == data.drama_id
        )
    )
    if existing:
        w = await db.scalar(
            select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user_id)
        )
        return PayCreateOut(paid=True, already_owned=True, drama_id=data.drama_id,
                            balance=to_float(w.balance) if w else None,
                            order_no=existing.order_no)

    price = q2(drama.price)
    order_no = f"DR{uuid.uuid4().hex[:16].upper()}"

    if price <= 0:
        db.add(DramaPurchase(tenant_id=tenant_id, user_id=user_id, drama_id=drama.id,
                             amount=0.0, order_no=order_no))
        await db.commit()
        # 解锁状态变了：让 entitlements / state / play-url 的缓存立即失效
        await bump_namespace("owned")
        w = await db.scalar(
            select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user_id)
        )
        return PayCreateOut(paid=True, already_owned=False, drama_id=drama.id,
                            balance=to_float(w.balance) if w else None,
                            order_no=order_no)

    wallet = await db.scalar(
        select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user_id)
    )
    if not wallet:
        raise HTTPException(status_code=400, detail="钱包不存在，请先充值")
    try:
        new_balance = await apply_wallet(
            db, tenant_id=tenant_id, user_id=user_id,
            amount=-price, record_type="consume",
            order_no=order_no, remark=f"解锁短剧：{drama.title}",
        )
    except InsufficientBalanceError:
        raise HTTPException(
            status_code=402,
            detail=f"余额不足，需 ¥{price:.2f}，请先充值")

    db.add(DramaPurchase(tenant_id=tenant_id, user_id=user_id, drama_id=drama.id,
                         amount=price, order_no=order_no))
    await db.commit()
    # 解锁状态变了：让 entitlements / state / play-url 的缓存立即失效
    await bump_namespace("owned")
    return PayCreateOut(paid=True, already_owned=False, drama_id=drama.id,
                        balance=to_float(new_balance), order_no=order_no)

# ============================================================
# 后台管理（Web 控制台 /drama-admin）
# 说明：与观众端 /drama/{id} 分开前缀，避免路径参数把 admin 当成 id
# ============================================================

def _compliance_status(d: Drama) -> str:
    """合规齐备度：published 且缺备案号 → missing_filing；缺素材授权 → missing_license。"""
    if d.status != "published":
        return "not_published"
    if not (d.filing_no or "").strip():
        return "missing_filing"
    if not (d.asset_license or "").strip():
        return "missing_license"
    return "complete"

def _to_admin_out(d: Drama, purchase_count: int = 0) -> dict:
    return {
        "id": d.id,
        "title": d.title,
        "cover": d.cover,
        "description": d.description,
        "price": to_float(d.price),
        "final_video_url": d.final_video_url,
        "free_preview_sec": int(d.free_preview_sec or 0),
        "status": d.status,
        "sort": int(d.sort or 0),
        "tenant_id": d.tenant_id,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "purchase_count": purchase_count,
        # 合规
        "filing_no": d.filing_no,
        "ai_generated": bool(d.ai_generated) if d.ai_generated is not None else True,
        "ai_label_text": d.ai_label_text,
        "asset_license": d.asset_license,
        "compliance_note": d.compliance_note,
        "compliance_status": _compliance_status(d),
    }

@router.get("/drama-admin/list")
async def admin_drama_list(
    keyword: str = Query(""),
    status: str = Query(""),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    if not getattr(user, "is_admin", False):
        raise HTTPException(403, "admin only")
    stmt = select(Drama)
    if keyword:
        stmt = stmt.where(Drama.title.like(f"%{keyword}%"))
    if status:
        stmt = stmt.where(Drama.status == status)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    res = await db.execute(
        stmt.order_by(Drama.sort.desc(), Drama.id.desc()).offset((page - 1) * size).limit(size)
    )
    rows = res.scalars().all()

    counts = {}
    if rows:
        cres = await db.execute(
            select(DramaPurchase.drama_id, func.count(DramaPurchase.id))
            .where(DramaPurchase.drama_id.in_([r.id for r in rows]))
            .group_by(DramaPurchase.drama_id)
        )
        counts = {int(k): int(v) for k, v in cres.all()}
    return {
        "list": [_to_admin_out(r, counts.get(r.id, 0)) for r in rows],
        "total": int(total),
        "page": page,
        "size": size,
    }

@router.post("/drama-admin", response_model=DramaAdminOut)
async def admin_drama_create(
    data: DramaAdminCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    if data.status not in ("draft", "published", "offline"):
        raise HTTPException(status_code=400, detail="status 只能是 draft / published / offline")
    obj = Drama(
        title=data.title,
        cover=data.cover,
        description=data.description,
        price=q2(data.price),
        final_video_url=data.final_video_url,
        free_preview_sec=int(data.free_preview_sec or 0),
        status="draft",  # 新建一律草稿; 上架只能走 /status(挂 publish_guard), 不信任入参
        sort=int(data.sort or 0),
        tenant_id=data.tenant_id if data.tenant_id is not None else 0,
        filing_no=(data.filing_no or "").strip() or None,
        ai_generated=bool(data.ai_generated),
        ai_label_text=(data.ai_label_text or "本剧由AI生成").strip(),
        asset_license=(data.asset_license or "").strip() or None,
        compliance_note=data.compliance_note,
    )
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    await bump_namespace("drama")  # 列表/详情缓存整命名空间失效
    await bump_namespace("owned")  # 新剧目可能带价格/免费属性，解锁包要重算
    return _to_admin_out(obj)

@router.put("/drama-admin/{drama_id}", response_model=DramaAdminOut)
async def admin_drama_update(
    drama_id: int,
    data: DramaAdminUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    obj = await db.scalar(select(Drama).where(Drama.id == drama_id))
    if not obj:
        raise HTTPException(status_code=404, detail="剧目不存在")
    payload = data.model_dump(exclude_unset=True)
    if "status" in payload and payload["status"] not in ("draft", "published", "offline"):
        raise HTTPException(status_code=400, detail="status 只能是 draft / published / offline")
    for k, v in payload.items():
        if k == "price" and v is not None:
            setattr(obj, k, q2(v))
        elif k in ("filing_no", "asset_license", "ai_label_text"):
            setattr(obj, k, (v or "").strip() or None)
        elif v is not None:
            setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    await bump_namespace("drama")
    # 改价格/上下架会改变「免费剧自动解锁」的集合，以及 play-url 缓存的原始地址指纹
    await bump_namespace("owned")
    await bump_namespace("playurl")
    return _to_admin_out(obj)

@router.delete("/drama-admin/{drama_id}")
async def admin_drama_delete(
    drama_id: int,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    obj = await db.scalar(select(Drama).where(Drama.id == drama_id))
    if not obj:
        raise HTTPException(status_code=404, detail="剧目不存在")
    purchased = await db.scalar(
        select(func.count(DramaPurchase.id)).where(DramaPurchase.drama_id == drama_id)
    )
    if purchased:
        raise HTTPException(
            status_code=400,
            detail=f"该剧目已有 {purchased} 条解锁记录，不能删除；请改为下架（status=offline）",
        )
    await db.delete(obj)
    await db.commit()
    await bump_namespace("drama")
    await bump_namespace("owned")
    await bump_namespace("playurl")
    return {"msg": "已删除", "drama_id": drama_id}

@router.post("/drama-admin/{drama_id}/status")
async def admin_drama_status(
    drama_id: int,
    data: StatusUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    if data.status not in ("draft", "published", "offline"):
        raise HTTPException(status_code=400, detail="status 只能是 draft / published / offline")
    obj = await db.scalar(select(Drama).where(Drama.id == drama_id))
    if not obj:
        raise HTTPException(status_code=404, detail="剧目不存在")

    # 严格模式下，上架必须已填备案号，否则 400（默认关闭，避免历史数据被一次性卡死）
    if data.status == "published" and settings.COMPLIANCE_STRICT:
        if not (obj.filing_no or "").strip():
            raise HTTPException(
                status_code=400,
                detail="上架被拒绝：未填写备案号。请在剧目编辑里补充「备案号」后再上架（可关闭 COMPLIANCE_STRICT 跳过此校验）",
            )


    # ===== 发布前置校验: 成片验真 + 观众字段洁净(与备案号校验平级) =====
    if data.status == "published" and settings.COMPLIANCE_STRICT:
        from src.core.publish_guard import assert_drama_publishable
        await assert_drama_publishable(obj)
    obj.status = data.status
    await db.commit()
    await bump_namespace("drama")
    # 下架的剧不能再签发播放地址，缓存必须一起失效
    await bump_namespace("owned")
    await bump_namespace("playurl")
    return {"msg": "已更新", "drama_id": drama_id, "status": data.status,
            "compliance_status": _compliance_status(obj)}

@router.get("/drama-admin/compliance/summary")
async def admin_compliance_summary(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """合规看板：已上架剧目里缺备案号 / 缺素材授权 / 未标 AI 的数量与清单。"""
    res = await db.execute(select(Drama).where(Drama.status == "published"))
    rows = res.scalars().all()
    missing_filing, missing_license, no_ai_label, complete = [], [], [], []
    for d in rows:
        item = {"id": d.id, "title": d.title, "filing_no": d.filing_no}
        if not (d.filing_no or "").strip():
            missing_filing.append(item)
        if not (d.asset_license or "").strip():
            missing_license.append(item)
        if d.ai_generated and not (d.ai_label_text or "").strip():
            no_ai_label.append(item)
        if (d.filing_no or "").strip() and (d.asset_license or "").strip():
            complete.append(d.id)

    return {
        "strict_mode": bool(settings.COMPLIANCE_STRICT),
        "published_total": len(rows),
        "complete_total": len(complete),
        "missing_filing_count": len(missing_filing),
        "missing_license_count": len(missing_license),
        "missing_ai_label_count": len(no_ai_label),
        "missing_filing": missing_filing,
        "missing_license": missing_license,
        "missing_ai_label": no_ai_label,
    }
