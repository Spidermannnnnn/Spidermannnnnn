import os
import json
import hashlib
import uuid
import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select, String, Integer, Float, Text, DateTime, JSON
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column
from src.db.database import Base
from src.db.database import AsyncSessionLocal

log = logging.getLogger("src.core.queue")


def _now():
    return datetime.now(timezone.utc)

def hash_script(title, shots, episode=1):
    raw = json.dumps({"t": title, "e": episode,
                      "s": [{"r": s.get("role"), "x": s.get("text"), "d": s.get("dur")} for s in shots]},
                     ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()



class GenJob(Base):
    __tablename__ = "gen_job"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    idem_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    script_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    episode_id: Mapped[int] = mapped_column(Integer, default=1)
    stage: Mapped[str] = mapped_column(String(20), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    err: Mapped[str | None] = mapped_column(Text, nullable=True)
    log: Mapped[str | None] = mapped_column(Text, nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    locked_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    max_attempt: Mapped[int] = mapped_column(Integer, default=2)
    created_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    finished_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)


async def enqueue(db, episode_id, script_hash, payload, idem_key=None, ttl_reuse=3600):
    key = idem_key or ("sh:" + script_hash)
    if ttl_reuse:
        since = _now() - __import__("datetime").timedelta(seconds=ttl_reuse)
        old = (await db.execute(select(GenJob).where(GenJob.script_hash == script_hash,
                                                     GenJob.stage == "done",
                                                     GenJob.finished_at >= since)
                                .order_by(GenJob.finished_at.desc()).limit(1))).scalars().first()
        if old is not None:
            return old
    # 同幂等键仍在途（未失败）的任务：直接复用，避免重复入队撞唯一键
    in_flight = (await db.execute(select(GenJob).where(GenJob.idem_key == key)
                                  .order_by(GenJob.created_at.desc()).limit(1))
                 ).scalars().first()
    if in_flight is not None and in_flight.stage != "failed":
        return in_flight
    job = GenJob(id=uuid.uuid4().hex, idem_key=key, script_hash=script_hash,
                 episode_id=episode_id, payload=payload or {}, stage="queued", log="queued")
    db.add(job)
    try:
        await db.commit()
    except IntegrityError:
        # 并发/重复提交撞上 ix_gen_job_idem_key：回查同键最近一条返回，空再抛
        await db.rollback()
        existing = (await db.execute(select(GenJob).where(GenJob.idem_key == key)
                                     .order_by(GenJob.created_at.desc()).limit(1))
                    ).scalars().first()
        if existing is not None:
            log.info("enqueue 撞幂等键，复用既有 job %s (%s)", existing.id, existing.stage)
            return existing
        raise
    await db.refresh(job)
    return job


async def claim_next(db, worker):
    q = (select(GenJob).where(GenJob.stage.in_(["queued", "failed"]),
                              GenJob.attempt < GenJob.max_attempt)
         .order_by(GenJob.created_at.asc()).with_for_update(skip_locked=True).limit(1))
    job = (await db.execute(q)).scalars().first()
    if job is None:
        await db.commit(); return None
    job.stage, job.locked_by, job.locked_at = "shotting", worker, _now()
    job.attempt, job.progress, job.err = job.attempt + 1, 0, None
    await db.commit(); await db.refresh(job)
    return job


async def set_stage(db, job, stage, progress=None, line=None):
    job.stage = stage
    if progress is not None:
        job.progress = max(0, min(100, progress))
    if line:
        job.log = ((job.log or "") + chr(10) + line)[-4000:]
    await db.commit()


async def finish(db, job, result):
    job.stage, job.result, job.progress, job.finished_at = "done", result, 100, _now()
    job.locked_by, job.locked_at = None, None
    job.log = (job.log or "") + chr(10) + "done"
    await db.commit()


async def fail(db, job, err):
    job.err = err[-2000:]
    if job.attempt < job.max_attempt:
        job.stage, job.locked_by, job.locked_at = "queued", None, None
    else:
        job.stage, job.finished_at = "failed", _now()
        job.locked_by, job.locked_at = None, None
    await db.commit()


async def get_job(db, job_id):
    return (await db.execute(select(GenJob).where(GenJob.id == job_id))).scalars().first()


async def job_public(j):
    return {"job_id": j.id, "ok": j.stage == "done", "running": j.stage in ("queued", "shotting"),
            "stage": j.stage, "progress": j.progress,
            "log": (j.log or "").split(chr(10))[-12:], "result": j.result, "err": j.err,
            "attempt": j.attempt, "episode_id": j.episode_id}


async def run_loop(handler, worker=None, idle=2.0, stop=None):
    worker = worker or ("gen-" + str(os.getpid()))
    log.warning("[queue] worker %s up (pid=%s)", worker, os.getpid())
    while stop is None or not stop.is_set():
        try:
            async with AsyncSessionLocal() as db:
                job = await claim_next(db, worker)
                if job is None:
                    await db.commit()
                    await asyncio.sleep(idle); continue
                jid = job.id
                try:
                    await handler(job, db)
                    await db.commit()
                except Exception as e:
                    log.exception("[queue] job %s boom: %s", jid[:8], e)
                    try:
                        await db.rollback()
                        j = await get_job(db, jid)
                        if j is not None:
                            await fail(db, j, type(e).__name__ + ": " + str(e))
                            # __REFUND_ON_FAIL_V1__ 失败自动退还预扣(已结算/重复/无预扣由release内部护栏兜住)
                            try:
                                from src.core.billing import release_render_minutes
                                _pl = (getattr(j, 'payload', None) or {})
                                _tid = int(_pl.get('tenant_id') or 0)
                                _tk = _pl.get('billing_task_id') or jid
                                _rr = await release_render_minutes(_tid, _tk, '短剧生成失败退还: ' + type(e).__name__)
                                log.warning('[计费]失败退还 tid=%s task=%s -> %s', _tid, _tk[:8], _rr)
                            except Exception as _re:
                                log.exception('[计费]失败退还异常: %s', _re)

                            log.warning("[queue] job %s -> %s attempt=%d err=%s",
                                        jid[:8], j.stage, j.attempt, (j.err or "")[:80])
                    except Exception:
                        log.exception("[queue] fail() 自己也炸了")
        except Exception as e:
            log.exception("[queue] outer: %s", e)
            await asyncio.sleep(idle)