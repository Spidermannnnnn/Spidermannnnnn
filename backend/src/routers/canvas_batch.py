from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.database import AsyncSessionLocal
from src.models.asset import Asset
from src.models.canvas import Canvas
from src.core.auth import get_current_user
from src.config import settings
from typing import List, Optional
import json
from openai import OpenAI

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

# 大模型client，兼容DeepSeek/Qwen OpenAI兼容接口 —— 惰性初始化，避免无 API Key 时 import 阶段直接炸掉
def _get_llm_client():
    api_key = getattr(settings, "DEEPSEEK_API_KEY", "") or getattr(settings, "LLM_API_KEY", "")
    if not api_key:
        raise HTTPException(status_code=501, detail="大模型未配置 API Key")
    return OpenAI(base_url=getattr(settings, "DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1") or "https://api.deepseek.com/v1", api_key=api_key)

@router.post("/batch_import_asset")
async def batch_import_asset_nodes(
    tenant_id: int,
    user_id: int,
    canvas_id: int,
    asset_ids: List[int],
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    from sqlalchemy import select
    res = await db.execute(select(Canvas).where(Canvas.id == canvas_id, Canvas.tenant_id == tenant_id))
    canvas = res.scalar_one_or_none()
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    nodes = json.loads(canvas.nodes) if canvas.nodes else []
    asset_res = await db.execute(select(Asset).where(Asset.id.in_(asset_ids), Asset.tenant_id == tenant_id))
    assets = asset_res.scalars().all()
    for idx, ast in enumerate(assets):
        nid = f"n_{ast.id}_{canvas_id}_{idx}"
        nodes.append({
            "id": nid,
            "type": "drama-node",
            "position": {"x": 400, "y": 120 + idx * 140},
            "data": {
                "label": ast.name,
                "category": "material",
                "duration": 5,
                "config": {"materialId": ast.id, "materialType": ast.type}
            }
        })
    canvas.nodes = json.dumps(nodes, ensure_ascii=False)
    await db.commit()
    return {"msg": f"成功导入{len(assets)}个素材节点"}

@router.post("/batch_gen_script_stream")
async def batch_gen_script_stream(
    tenant_id: int,
    user_id: int,
    canvas_id: int,
    node_ids: List[str],
    prompt: str,
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    from sqlalchemy import select
    res = await db.execute(select(Canvas).where(Canvas.id == canvas_id, Canvas.tenant_id == tenant_id))
    canvas = res.scalar_one_or_none()
    if not canvas:
        raise HTTPException(status_code=404, detail="画布不存在")
    nodes = json.loads(canvas.nodes) if canvas.nodes else []
    target_nodes = [n for n in nodes if n["id"] in node_ids and n["data"]["category"] == "avatar"]
    if not target_nodes:
        raise HTTPException(status_code=400, detail="没有找到选中的数字人节点")

    sys_prompt = """你是短剧编剧，为每个数字人生成一句简短对白，口语化、适合短视频短剧，按节点顺序输出，不要多余解释。"""
    user_prompt = f"剧情主题：{prompt}，一共{len(target_nodes)}个角色，逐个生成台词。"

    async def stream_generator():
        llm_client = _get_llm_client()
        stream = llm_client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            stream=True
        )
        full_text = ""
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                chunk_text = chunk.choices[0].delta.content
                full_text += chunk_text
                yield f"data: {json.dumps({'chunk': chunk_text, 'full': full_text}, ensure_ascii=False)}\n\n"
        # 流式结束后写入画布节点
        lines = [line.strip() for line in full_text.splitlines() if line.strip()]
        for i, node in enumerate(target_nodes):
            if i < len(lines):
                node["data"]["config"]["script"] = lines[i]
        canvas.nodes = json.dumps(nodes, ensure_ascii=False)
        await db.commit()
        yield f"data: {json.dumps({'done': True, 'msg': '台词已写入画布'}, ensure_ascii=False)}\n\n"
    return StreamingResponse(stream_generator(), media_type="text/event-stream")
