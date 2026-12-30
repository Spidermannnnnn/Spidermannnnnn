from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.core.auth import get_current_user
import re

router = APIRouter(prefix="/canvas_parse", tags=["剧本镜头解析"])

class ParseScriptReq(BaseModel):
    script_content: str

@router.post("/split_scene")
async def split_scene(req: ParseScriptReq, user = Depends(get_current_user)):
    """
    简单解析短剧剧本，按【第X集】切分，每一集拆成多个镜头卡片
    返回 VueFlow nodes / edges 结构
    """
    content = req.script_content
    # 按第X集分割
    ep_pattern = re.compile(r"第(\d+)集")
    ep_blocks = ep_pattern.split(content)
    nodes = []
    edges = []
    node_id = 1
    prev_id = None

    for idx, block in enumerate(ep_blocks):
        if not block.strip():
            continue
        ep_num = ep_blocks[idx-1] if idx>0 else ""
        # 按换行切台词，简单拆分镜头
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        shot_counter = 1
        for line in lines:
            # 区分场景说明 / 台词
            if line.startswith("【") or line.startswith("场景"):
                node_type = "scene"
                label = f"【场景】{line}"
            elif ":" in line:
                node_type = "dialogue"
                label = f"台词：{line}"
            else:
                node_type = "desc"
                label = f"描述：{line}"

            node = {
                "id": str(node_id),
                "type": node_type,
                "position": {"x": (int(ep_num)-1)*320, "y": shot_counter*130},
                "data": {"label": label, "ep": ep_num, "shot": shot_counter}
            }
            nodes.append(node)
            # 连线：上一个节点连到当前
            if prev_id is not None:
                edges.append({
                    "id": f"e{prev_id}-{node_id}",
                    "source": str(prev_id),
                    "target": str(node_id),
                    "type": "default"
                })
            prev_id = node_id
            node_id += 1
            shot_counter += 1
    return {"nodes": nodes, "edges": edges}
