# -*- coding: utf-8 -*-
"""旧画布渲染链路：节点类型归一化 + 预扣估算兜底 纯函数单测。

历史 flow_graph 里同一类镜头节点被写成 avatar/human/talking_head/shot/video 等
碎片化 type 名，导致旧链路静默落入空分支、合并器报「没有可拼接片段」。
"""
import ast
import pathlib
import sys

BACKEND = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def _load_module_source():
    src = (BACKEND / "src" / "tasks" / "drama_render_task.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    return tree


def test_human_node_aliases_recognized():
    """数字人/镜头节点的历史别名都应进 HUMAN_NODE_TYPES。"""
    tree = _load_module_source()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "HUMAN_NODE_TYPES":
            names = {e.value for e in node.value.elts}
            break
    else:
        raise AssertionError("未找到 HUMAN_NODE_TYPES")
    for alias in ("digital_human", "avatar", "human", "talking_head", "shot", "video"):
        assert alias in names


def test_safe_minutes_falls_back_and_clamps():
    """999 占位值钳到上限；非法/非正值回退默认。"""
    from src.routers.drama_render import _safe_minutes, MAX_PREPAY_MINUTES, DEFAULT_PREPAY_MINUTES

    assert _safe_minutes(999) == MAX_PREPAY_MINUTES
    assert _safe_minutes(0) == DEFAULT_PREPAY_MINUTES
    assert _safe_minutes(-3) == DEFAULT_PREPAY_MINUTES
    assert _safe_minutes(None) == DEFAULT_PREPAY_MINUTES
    assert _safe_minutes("abc") == DEFAULT_PREPAY_MINUTES
    assert _safe_minutes(2.5) == 2.5
