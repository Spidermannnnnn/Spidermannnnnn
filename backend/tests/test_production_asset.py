# -*- coding: utf-8 -*-
"""角色主体库一致性：三视图取值优先级、回退 ref_images、字段透传。

不连库：直接构造 ProdAsset 实例，校验任务链路取参考图的顺序与路由字典序列化。
跑:  .venv/Scripts/python.exe -m pytest -q tests/test_production_asset.py
"""
from src.models.production import ProdAsset, ProdShot
from src.routers.production import _asset_dict, _shot_dict
from src.tasks.prod_shot_task import _asset_refs, _build_prompt


def test_asset_refs_prefers_views_over_ref_images():
    a = ProdAsset(
        ref_images=["https://x/flat.jpg"],
        views={"front": "https://x/front.jpg", "side": "https://x/side.jpg",
               "back": "", "expression": ["https://x/exp1.jpg"]},
    )
    assert _asset_refs(a) == ["https://x/front.jpg", "https://x/side.jpg", "https://x/exp1.jpg"]


def test_asset_refs_falls_back_to_flat_list():
    a = ProdAsset(ref_images=["https://x/a.jpg", "https://x/b.jpg"], views={})
    assert _asset_refs(a) == ["https://x/a.jpg", "https://x/b.jpg"]


def test_asset_refs_dedup_preserve_order():
    a = ProdAsset(views={"front": "https://x/dup.jpg", "side": "https://x/dup.jpg",
                          "expression": ["https://x/dup.jpg"]})
    assert _asset_refs(a) == ["https://x/dup.jpg"]


def test_asset_dict_exposes_consistency_fields():
    a = ProdAsset(
        tenant_id=1, drama_id=1, kind="character", name="主角",
        ref_images=["https://x/flat.jpg"],
        views={"front": "https://x/front.jpg", "side": "", "back": "", "expression": []},
        seed="seed-42", cross_drama=False, consistency={"face_hash": "abc"},
    )
    d = _asset_dict(a)
    assert d["seed"] == "seed-42"
    assert d["cross_drama"] is False
    assert d["views"]["front"] == "https://x/front.jpg"
    assert d["consistency"] == {"face_hash": "abc"}


def test_shot_dict_exposes_grid_lighting_extend_replay():
    s = ProdShot(
        tenant_id=1, drama_id=1,
        shot_grid={"layout": "9", "options": [{"angle": "正面", "prompt": "中景"}]},
        lighting={"preset": "电影感夜景", "key": "侧逆光", "rim": "轮廓光"},
        extend={"direction": "向后延长 5 秒"}, replay_url="https://x/ref.mp4",
    )
    d = _shot_dict(s)
    assert d["shot_grid"]["layout"] == "9"
    assert d["lighting"]["key"] == "侧逆光"
    assert d["extend"]["direction"] == "向后延长 5 秒"
    assert d["replay_url"] == "https://x/ref.mp4"


def test_build_prompt_includes_lighting_and_extend():
    s = ProdShot(
        prompt="主角走近窗前", aspect="9:16",
        lighting={"preset": "电影感夜景", "key": "侧逆光", "rim": "轮廓光"},
        extend={"direction": "向后延长 5 秒"},
    )
    text = _build_prompt(s, [])
    assert "灯光：电影感夜景，侧逆光，轮廓光" in text
    assert "画面推演方向：向后延长 5 秒" in text
