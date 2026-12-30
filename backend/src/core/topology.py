"""流程图排序：把 Vue Flow 风格的 {nodes, edges} 转成按执行顺序排列的节点列表

设计取舍：
- 只做拓扑排序，不校验业务合法性（节点类型、必填参数由调用方处理）
- 同级节点按原始数组顺序执行，保证「同样的图跑两次顺序一致」
- 有环直接抛错，避免渲染任务静默跑偏
"""
from __future__ import annotations

from collections import defaultdict, deque


class CycleError(ValueError):
    """流程图存在环"""


def _node_id(node: dict) -> str:
    return str(node.get("id", ""))


def topological_sort(graph: dict | list | None) -> list[dict]:
    """返回排好序的节点列表。

    接受三种输入：
    - {"nodes": [...], "edges": [...]}（Vue Flow 标准结构）
    - 已经是节点列表（无依赖，按顺序返回）
    - None / 空 → 返回空列表
    """
    if not graph:
        return []
    if isinstance(graph, list):
        return [n for n in graph if isinstance(n, dict)]

    nodes: list[dict] = [n for n in (graph.get("nodes") or []) if isinstance(n, dict)]
    if not nodes:
        return []
    edges: list[dict] = [e for e in (graph.get("edges") or []) if isinstance(e, dict)]

    ids = [_node_id(n) for n in nodes]
    index = {nid: i for i, nid in enumerate(ids)}
    # 按出现次数统计入度，重复节点 id 只算一次，防止脏数据把图判成环
    indeg: dict[str, int] = {nid: 0 for nid in ids}
    children: dict[str, list[str]] = defaultdict(list)

    for e in edges:
        src = str(e.get("source", ""))
        dst = str(e.get("target", ""))
        if src not in indeg or dst not in indeg or src == dst:
            continue  # 悬空边 / 自环，忽略
        children[src].append(dst)
        indeg[dst] += 1

    # 入度为 0 的按原始顺序排队，保证稳定性
    order_pool = [nid for nid in ids if indeg[nid] == 0]
    queue = deque(order_pool)
    seen: list[str] = []
    while queue:
        cur = queue.popleft()
        seen.append(cur)
        for nxt in children[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    if len(seen) < len(ids):
        left = [nid for nid in ids if nid not in seen]
        raise CycleError(f"流程图存在循环依赖，涉及节点：{left}")

    by_id = {nid: n for nid, n in zip(ids, nodes)}
    return [by_id[nid] for nid in seen]


def upstream_ids(graph: dict | list | None, node_id: str) -> list[str]:
    """某个节点的直接上游节点 id 列表（用于取上游产物，如 TTS 音频）"""
    if not isinstance(graph, dict):
        return []
    dst = str(node_id)
    return [
        str(e.get("source"))
        for e in (graph.get("edges") or [])
        if isinstance(e, dict) and str(e.get("target")) == dst
    ]
