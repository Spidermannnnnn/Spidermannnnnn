from typing import List, Dict, Any
from collections import deque


def topological_sort(nodes: List[Dict], edges: List[Dict]) -> List[str]:
    """
    输入 nodes, edges，返回节点执行顺序
    检测环，有环直接抛异常
    """
    node_ids = {n["id"] for n in nodes}
    adj: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    in_degree: Dict[str, int] = {nid: 0 for nid in node_ids}

    for e in edges:
        s = e["source"]
        t = e["target"]
        if s not in node_ids or t not in node_ids:
            continue
        adj[s].append(t)
        in_degree[t] += 1

    q = deque([nid for nid, cnt in in_degree.items() if cnt == 0])
    order = []

    while q:
        u = q.popleft()
        order.append(u)
        for v in adj[u]:
            in_degree[v] -= 1
            if in_degree[v] == 0:
                q.append(v)

    if len(order) != len(node_ids):
        raise ValueError("DAG 存在环路，无法执行工作流")
    return order


def build_node_input_context(
    node_id: str,
    edges: List[Dict],
    node_outputs: Dict[str, Any]
) -> Dict[str, Any]:
    """收集上游节点输出，作为当前节点输入上下文"""
    ctx = {}
    for e in edges:
        if e["target"] == node_id:
            src_id = e["source"]
            ctx[src_id] = node_outputs.get(src_id, {})
    return ctx
