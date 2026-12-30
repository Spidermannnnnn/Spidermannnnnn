"""AI 剧本生成与剧本管理（/api/v1/script/*）。

相对原实现修的问题：
1. 用**同步** ``OpenAI`` 客户端在 async 生成器里调流式接口 —— 每个 token 都在阻塞事件循环，
   一个用户在生成剧本，同进程所有请求（包括别人的播放地址签发）都得排队。改成 ``AsyncOpenAI``。
2. 各接口直接 return ORM 对象，序列化会带 ``_sa_instance_state``；改成显式字段 dict。
3. 前端在用的 ``/script/save``、``/script/ai-gen``、``/script/tts`` 后端原本不存在（404），
   这里补上（``/script/render`` 明确指向新的渲染任务接口，不再假装能同步出片）。
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select

from src.config import settings
from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.canvas import Canvas
from src.models.script import Script

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/script", tags=["AI剧本生成｜剧本管理"])

# 短剧编剧系统提示词


class ScriptGenReq(BaseModel):
    topic: str
    ep_count: int = 10
    style: str = "cool"


class ScriptUpdateReq(BaseModel):
    title: str | None = None
    content: str | None = None
    topic: str | None = None
    style: str | None = None
    ep_count: int | None = None


class ScriptTTSReq(BaseModel):
    text: str
    voice_id: str | None = None


SYS_PROMPT = """
你是专业竖屏短剧编剧，严格遵守短剧规则：
1. 每一集开头3秒必须有钩子：羞辱、反转、危机、背叛；
2. 单集60~90秒，台词为主，少大段旁白；
3. 每一集结尾必须留悬念钩子，引导看下一集；
4. 风格可选：cool=爽文逆袭、sweet=甜宠、mystery=悬疑；
5. 输出格式：【剧名】、人物小传，然后逐集：第X集 + 场景+人物+台词；
不要多余解释，直接输出剧本。
"""


def _iso(v) -> str | None:
    """created_at 在库里可能是 str（老数据/列类型不统一），统一成字符串。"""
    if v is None:
        return None
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def _row(s: Script) -> dict:
    return {
        "id": s.id,
        "title": s.title,
        "topic": s.topic,
        "style": s.style,
        "ep_count": s.ep_count,
        "content": s.content,
        "created_at": _iso(s.created_at),
    }


def _client():
    """有 DEEPSEEK_API_KEY 就返回真实客户端；没有返回 None，由调用方走本地兜底。"""
    if not settings.DEEPSEEK_API_KEY:
        return None
    from openai import AsyncOpenAI

    return AsyncOpenAI(
        api_key=settings.DEEPSEEK_API_KEY,
        base_url=settings.DEEPSEEK_BASE_URL or None,
        timeout=60.0,
    )


FALLBACK_BANNER = "【本地兜底模板｜非 AI 生成】"


def _fallback_script(req: ScriptGenReq) -> str:
    """未配置模型 Key 时的确定性模板。

    目的只有一个：让「剧本生成 → 保存 → 导入画布」的页面流程能完整走通，
    同时用醒目的横幅明确告诉使用者这不是模型产出，避免误判为真实 AI 结果。
    """
    style_name = {"cool": "爽文逆袭", "sweet": "甜宠", "mystery": "悬疑"}.get(req.style, req.style)
    eps = max(1, min(int(req.ep_count or 1), 10))
    lines = [
        FALLBACK_BANNER,
        "说明：当前未配置 DEEPSEEK_API_KEY，以下内容由系统内置模板生成，"
        "仅用于跑通流程，不是模型输出。",
        "",
        f"【剧名】{req.topic}（模板示例）",
        f"【类型】{style_name}竖屏短剧 · 共 {eps} 集（模板仅展示前 {eps} 集结构）",
        "【人物小传】",
        "· 主角：被低估的普通人，第一集遭遇羞辱，随后逐步反转。",
        "· 对手：掌握资源的上位者，持续制造冲突。",
        "· 助攻：主角身边唯一信任他的人，负责推动关键线索。",
        "",
    ]
    for i in range(1, eps + 1):
        lines += [
            f"第{i}集",
            "场景：夜间 · 城市街角 / 室内（模板占位）",
            "人物：主角、对手、助攻",
            f"台词：主角——「这件事，今天必须有个结果。」（第{i}集模板台词）",
            f"钩子：第{i}集结尾留下一个悬念，引导观众继续看下一集。",
            "",
        ]
    lines += ["【END 本地兜底模板】", "配置 DEEPSEEK_API_KEY 后重新生成即可得到真实模型剧本。"]
    return "\n".join(lines)


async def _fallback_stream(text: str):
    """按小块吐字，模拟流式，避免前端进度条瞬间完成显得异常。"""
    step = 48
    for i in range(0, len(text), step):
        yield text[i:i + step]
        await asyncio.sleep(0.02)


async def stream_generator(req: ScriptGenReq, user, client=None):
    # client 为 None 表示没有模型 Key，走本地模板兜底，而不是把请求打成 503
    if client is None:
        text = _fallback_script(req)
        async for chunk in _fallback_stream(text):
            yield chunk
        full = text
    else:
        prompt = f"主题：{req.topic}，风格：{req.style}，一共{req.ep_count}集竖屏短剧剧本"
        full = ""
        try:
            stream = await client.chat.completions.create(
                model=settings.DEEPSEEK_MODEL,
                messages=[{"role": "system", "content": SYS_PROMPT},
                          {"role": "user", "content": prompt}],
                stream=True,
                temperature=0.7,
            )
            async for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    full += delta
                    yield delta
        finally:
            await client.close()

    async with AsyncSessionLocal() as session:
        suffix = "（本地兜底）" if client is None else ""
        new_script = Script(
            title=f"{req.topic}_{req.style}_短剧{suffix}"[:100],
            topic=req.topic,
            style=req.style,
            ep_count=req.ep_count,
            content=full,
            user_id=user.id,
            tenant_id=getattr(user, "tenant_id", None),
        )
        session.add(new_script)
        await session.commit()
    yield "\n\n---SCRIPT_SAVED---"


@router.post("/generate")
@router.post("/ai-gen")
async def generate_script(req: ScriptGenReq, user=Depends(get_current_user)):
    client = _client()
    headers = {"Cache-Control": "no-cache",
               "X-AI-Provider": "deepseek" if client else "local-template",
               "X-AI-Fallback": "false" if client else "true"}
    return StreamingResponse(stream_generator(req, user, client=client),
                             media_type="text/event-stream", headers=headers)


@router.get("/list")
async def script_list(page: int = 1, size: int = 10, user=Depends(get_current_user)):
    page, size = max(1, page), max(1, min(size, 100))
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(Script).where(Script.user_id == user.id)
                .order_by(Script.id.desc()).offset((page - 1) * size).limit(size)
            )
        ).scalars().all()
        total = (
            await session.execute(select(func.count(Script.id)).where(Script.user_id == user.id))
        ).scalar_one()
    return {"total": int(total), "items": [_row(s) for s in rows], "page": page, "size": size}


@router.post("/save")
async def script_save(req: ScriptUpdateReq, user=Depends(get_current_user)):
    """新建（不传 id）或按内容覆盖保存。老前端只传 content。"""
    if not (req.content or "").strip():
        raise HTTPException(400, "content 不能为空")
    async with AsyncSessionLocal() as session:
        obj = Script(
            title=(req.title or "未命名剧本")[:100],
            topic=req.topic or "",
            style=req.style or "cool",
            ep_count=req.ep_count or 1,
            content=req.content,
            user_id=user.id,
            tenant_id=getattr(user, "tenant_id", None),
        )
        session.add(obj)
        await session.commit()
        await session.refresh(obj)
        return {"msg": "保存成功", "script": _row(obj)}


@router.get("/{script_id}")
async def script_detail(script_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        obj = (
            await session.execute(
                select(Script).where(Script.id == script_id, Script.user_id == user.id)
            )
        ).scalars().first()
        if not obj:
            raise HTTPException(404, "剧本不存在")
        return _row(obj)


@router.put("/{script_id}")
async def script_update(script_id: int, req: ScriptUpdateReq, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        obj = (
            await session.execute(
                select(Script).where(Script.id == script_id, Script.user_id == user.id)
            )
        ).scalars().first()
        if not obj:
            raise HTTPException(404, "剧本不存在")
        for field in ("title", "topic", "style", "ep_count", "content"):
            v = getattr(req, field)
            if v is not None:
                setattr(obj, field, v)
        await session.commit()
        return {"msg": "更新成功"}


@router.delete("/{script_id}")
async def script_delete(script_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        obj = (
            await session.execute(
                select(Script).where(Script.id == script_id, Script.user_id == user.id)
            )
        ).scalars().first()
        if not obj:
            raise HTTPException(404, "剧本不存在")
        await session.delete(obj)
        await session.commit()
        return {"msg": "删除成功"}


@router.post("/{script_id}/import_canvas")
async def import_to_canvas(script_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        script = (
            await session.execute(
                select(Script).where(Script.id == script_id, Script.user_id == user.id)
            )
        ).scalars().first()
        if not script:
            raise HTTPException(404, "剧本不存在")
        canvas = Canvas(
            title=f"【剧本导入】{script.title}"[:100],
            content=script.content,
            user_id=user.id,
            tenant_id=getattr(user, "tenant_id", None),
        )
        session.add(canvas)
        await session.commit()
        await session.refresh(canvas)
        return {"msg": "导入画布成功", "canvas_id": canvas.id}


@router.post("/tts")
async def script_tts(req: ScriptTTSReq, user=Depends(get_current_user)):
    """老前端 `api/script.js` 调的 /script/tts：转交给 TTS 路由的同一套逻辑。"""
    from src.routers.tts import TTSGenReq, tts_generate_api

    voice = req.voice_id or "zh_female_shuangkuaisisi_moon_bigtts"
    return await tts_generate_api(TTSGenReq(text=req.text, voice_id=voice), user)


@router.post("/render")
async def script_render(user=Depends(get_current_user)):
    """剧本页「一键出片」的老入口已下线：渲染要走画布 + 异步任务。

    同步出片会占住一个请求几十分钟，是 1 亿 DAU 主线里必须去掉的东西，
    所以这里明确返回 410 并指路，而不是假装成功。
    """
    raise HTTPException(
        410,
        "该入口已下线：请用 POST /api/v1/drama-render/create 提交画布任务，"
        "并用 GET /task/stream/{task_id} 订阅进度",
    )
