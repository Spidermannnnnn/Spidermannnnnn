import json
import csv
import io
from fastapi import APIRouter, Depends, Query, Response, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from src.db.database import AsyncSessionLocal
from src.models.live_interactive import LiveInteractiveNode
from src.models.live_branch_log import LiveBranchLog
from src.models.danmaku_blacklist import DanmakuBlacklist
from src.core.auth import get_current_user, _validate_user, optional_oauth2_scheme
from src.config import settings

router = APIRouter(prefix="/branch", tags=["互动分支"])


async def get_internal_or_user(x_internal_token: str | None = Header(default=None),
                               token: str | None = Depends(optional_oauth2_scheme)):
    """内部 worker 携带 X-Internal-Token 免鉴权；否则走正常登录用户。"""
    if x_internal_token and x_internal_token == settings.INTERNAL_TOKEN:
        return None
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    return await _validate_user(token)


@router.get("/match")
async def match_branch_rule(
    canvas_id: int,
    current_node_id: str,
    text: str,
    stream_id: int,
    user = Depends(get_internal_or_user)
):
    async with AsyncSessionLocal() as session:
        # 黑名单校验
        black_stmt = select(DanmakuBlacklist.word)
        black_words = [r[0] for r in (await session.execute(black_stmt)).all()]
        for bw in black_words:
            if bw in text:
                return {"hit": False, "blocked": True, "reason": "命中黑名单"}

        stmt = select(LiveInteractiveNode).where(
            LiveInteractiveNode.canvas_id == canvas_id,
            LiveInteractiveNode.source_node_id == current_node_id
        ).order_by(LiveInteractiveNode.weight.asc())
        rows = (await session.execute(stmt)).scalars().all()

        for rule in rows:
            keywords = json.loads(rule.keywords) if rule.keywords else []
            for kw in keywords:
                if kw in text:
                    log = LiveBranchLog(
                        stream_id=stream_id,
                        canvas_id=canvas_id,
                        rule_id=rule.id,
                        source_node_id=current_node_id,
                        target_node_id=rule.target_node_id,
                        danmaku_text=text,
                        keyword_hit=kw
                    )
                    session.add(log)
                    await session.commit()
                    return {
                        "hit": True,
                        "target_node_id": rule.target_node_id,
                        "rule_id": rule.id,
                        "hit_keyword": kw
                    }
        return {"hit": False, "blocked": False}

@router.get("/log")
async def get_branch_log(
    stream_id: int,
    page: int = 1,
    page_size: int = 20,
    user = Depends(get_current_user)
):
    async with AsyncSessionLocal() as session:
        stmt = select(LiveBranchLog).where(LiveBranchLog.stream_id == stream_id).order_by(LiveBranchLog.created_at.desc())
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar()
        result = await session.execute(stmt.offset((page-1)*page_size).limit(page_size))
        items = result.scalars().all()
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "list": items
        }

@router.get("/stats")
async def branch_stats(
    stream_id: int,
    user = Depends(get_current_user)
):
    """统计：分支触发TOP、关键词热度TOP"""
    async with AsyncSessionLocal() as session:
        # 分支触发次数统计
        branch_sql = select(
            LiveBranchLog.source_node_id,
            LiveBranchLog.target_node_id,
            func.count(LiveBranchLog.id).label("cnt")
        ).where(LiveBranchLog.stream_id == stream_id).group_by(
            LiveBranchLog.source_node_id, LiveBranchLog.target_node_id
        ).order_by(func.count(LiveBranchLog.id).desc())
        branch_top = (await session.execute(branch_sql)).all()

        # 关键词热度
        kw_sql = select(
            LiveBranchLog.keyword_hit,
            func.count(LiveBranchLog.id).label("cnt")
        ).where(LiveBranchLog.stream_id == stream_id).group_by(
            LiveBranchLog.keyword_hit
        ).order_by(func.count(LiveBranchLog.id).desc())
        kw_top = (await session.execute(kw_sql)).all()

        return {
            "branch_top": [{"source":x[0], "target":x[1], "count":x[2]} for x in branch_top],
            "keyword_top": [{"word":x[0], "count":x[1]} for x in kw_top]
        }

@router.get("/export-csv")
async def export_log_csv(
    stream_id: int,
    user = Depends(get_current_user)
):
    async with AsyncSessionLocal() as session:
        stmt = select(LiveBranchLog).where(LiveBranchLog.stream_id == stream_id).order_by(LiveBranchLog.created_at.desc())
        rows = (await session.execute(stmt)).scalars().all()
        headers = ["时间", "弹幕", "命中关键词", "源节点", "目标节点"]
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        for r in rows:
            writer.writerow([
                r.created_at, r.danmaku_text, r.keyword_hit,
                r.source_node_id, r.target_node_id
            ])
        # utf-8-sig 便于 Excel 直接打开中文不乱码
        content = "\ufeff" + buf.getvalue()
        return StreamingResponse(
            iter([content.encode("utf-8")]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="stream_{stream_id}_branch_log.csv"'}
        )

def match_rule(text: str, rules):
    """纯函数：在给定规则集合中匹配关键词，返回命中的规则对象（供 WS 通道复用）。"""
    for rule in rules:
        keywords = json.loads(rule.keywords) if rule.keywords else []
        for kw in keywords:
            if kw and kw in text:
                return rule
    return None


# 黑名单CRUD
@router.get("/blacklist")
async def get_blacklist(user = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(DanmakuBlacklist))
        return {"list": res.scalars().all()}

@router.post("/blacklist")
async def add_blackword(word: str, user = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        exists = await session.scalar(select(DanmakuBlacklist).where(DanmakuBlacklist.word == word))
        if exists:
            return {"ok": False, "msg": "已存在"}
        session.add(DanmakuBlacklist(word=word))
        await session.commit()
        return {"ok": True}

@router.delete("/blacklist/{bid}")
async def del_blackword(bid:int, user = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        item = await session.scalar(select(DanmakuBlacklist).where(DanmakuBlacklist.id == bid))
        if not item:
            return {"ok":False,"msg":"不存在"}
        await session.delete(item)
        await session.commit()
        return {"ok":True}
