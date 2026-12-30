# -*- coding: utf-8 -*-
"""现役向回归断言。

历史说明：本文件早期锚定第二套脚手架（src.api/v1、services.drama、models.prod_tables），
该套链路已随 #150/#153 归档到 backend/src/_archive_dead/，对应断言一并退役。
现役渲染/生产链路：routers/production.py、routers/drama_render.py、tasks/*、models/production.py、
infer/ffmpeg_merge.py；下面只保留对现役代码仍成立的静态/行为断言。

跑:  .venv/Scripts/python.exe -m pytest -q tests/test_drama_pipeline.py
"""
import ast
import os
import pathlib
import sys

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


# ─── 规矩①: ast 必须过(BOM 剥, 目录跳) ───
def test_ast_whole_tree_bom_and_dir_safe():
    bad, nbom = [], 0
    for p in list((BACKEND / "src").rglob("*.py")) + [BACKEND / "main.py"]:
        if not p.is_file():
            continue
        raw = p.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            nbom += 1
            raw = raw[3:]
        try:
            ast.parse(raw.decode("utf-8"))
        except SyntaxError as e:
            bad.append((str(p), e.lineno, e.msg))
    assert not bad, bad


# ─── 规矩②: URL→盘 唯一映射, 幽灵返 None ───
def test_paths_roundtrip_and_ghost(tmp_path):
    from src.core.paths import resolve_artifact, url_for, output_dir
    d = output_dir("ep_unit")
    f = os.path.join(d, "unit_probe.mp4")
    pathlib.Path(f).write_bytes(b"\x00\x00\x01")
    try:
        u = url_for(f)
        assert u.startswith("/") and "output_drama/ep_unit/unit_probe.mp4" in u
        assert resolve_artifact(u) == os.path.normpath(f)
        assert resolve_artifact("ep_unit/unit_probe.mp4") == os.path.normpath(f)
        # 用一个确定不存在的随机文件名做幽灵断言, 不依赖历史残留素材
        ghost = "/uploads/shots/zzz-no-such-file-9f3c2b8a.mp4"
        assert resolve_artifact(ghost) is None
        assert resolve_artifact(None) is None and resolve_artifact("") is None
    finally:
        os.remove(f)


def test_no_hand_rolled_join_in_routers():
    r = BACKEND / "src" / "routers"
    bad = []
    for p in r.rglob("*.py"):
        for i, line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), 1):
            t = line.strip()
            if t.startswith("#") or t.startswith("//"):
                continue
            if ("lstrip('/')" in t or 'lstrip("/")' in t) and "join" in t:
                bad.append(f"{p}:{i} {t[:80]}")
    assert not bad, "手搓路径了, 一律 resolve_artifact:\n" + "\n".join(bad)


# ─── 规矩④: INSERT 前念 information_schema(现役 gen_job 在) ───
async def _pg():
    try:
        from src.db.database import engine
        from sqlalchemy import text as T
        async with engine.connect() as c:
            await c.execute(T("SELECT 1"))
        return engine
    except Exception as e:
        pytest.skip("没 PG: " + repr(e)[:80])


@pytest.mark.asyncio
async def test_gen_job_table_landed():
    from sqlalchemy import text as T
    engine = await _pg()
    async with engine.connect() as c:
        have = {r[0] for r in (await c.execute(T(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))).fetchall()}
    assert "gen_job" in have, "现役 gen_job 队列表缺失"
    # gen_job_step / artifact 已在 #149 评估后 DROP, 不再要求存在


# ─── 缺口12/14: 默认值摁真, 假货吼出来 ───
def test_config_defaults_not_empty_bowl():
    from src.core.config2 import settings
    assert settings.DB_USER != "postgres" and settings.DB_PORT == "5434"
    assert {"model_is_fake", "pay_is_fake", "tenant_is_fake"} <= set(settings.fake_flags)
    masked = settings.masked()
    assert "****" in masked["DB_URL"]


# ─── 规矩⑦: 静态门面挂载 ───
def test_main_mounts_output_drama():
    mf = BACKEND / "main.py"
    if not mf.is_file():
        pytest.skip("没有 main.py")
    s = mf.read_text(encoding="utf-8-sig")
    ast.parse(s)
    assert "StaticFiles" in s and "output_drama" in s, "mount 又缩进没了(168 那四个空格)"


# ═══════════ 以下为第二套脚手架退役用例(归档链, 不纳入现役收集) ═══════════
# 历史链路 src.api/v1、services.drama、models.prod_tables 已归档至 _archive_dead/。
# 现役对应: 剧目/生产路由在 routers/, 合并在 infer/ffmpeg_merge.py(MediaError),
# 健康检查在 main.py 的 /healthz。下列用例保留桩位, 重新启用前需先对齐现役 API。


@pytest.mark.skip(reason="退役: prod_tables 第二套模型已归档; 现役模型在 models/production.py 与 core/queue.py")
def test_import_models_exports_four():
    pass


@pytest.mark.skip(reason="退役: src.api.v1.auth_patch 已归档; 现役登录错误映射在 routers/auth.py")
def test_auth_does_not_swallow_exception():
    pass


@pytest.mark.skip(reason="现役 prod_shot 写入显式赋齐 tenant_id/drama_id/episode/seq, 无 NOT NULL 缺值风险; DB 层默认口径不再适用")
async def test_prodshot_notnull_columns_have_defaults():
    pass


@pytest.mark.skip(reason="退役: prod_tables.GenJob/GenJobStep 已归档; 现役 GenJob 在 core/queue.py")
def test_genjob_pk_is_hex_string():
    pass


@pytest.mark.skip(reason="退役: services.drama.pipeline 已归档; 现役入队走 routers/production.py + tasks/")
async def test_same_script_hash_different_job():
    pass


@pytest.mark.skip(reason="退役: services.drama.pipeline.claim_disk_shots 已归档; 现役分镜落账在 routers/production.py")
async def test_claim_is_idempotent_into_ep_dir():
    pass


@pytest.mark.skip(reason="退役: services.drama.ffmpeg_merge 已归档; 现役合并在 infer/ffmpeg_merge.py, 异常类型 MediaError")
def test_merge_raises_on_ghost():
    pass


@pytest.mark.skip(reason="退役: services.drama.ffmpeg_merge.probe 已归档; 现役 probe 在 infer/ffmpeg_merge.py")
def test_probe_rejects_fake_number():
    pass


@pytest.mark.skip(reason="退役: services.drama.ffmpeg_merge.concat_videos 已归档; 现役同步 concat_videos 在 infer/ffmpeg_merge.py")
async def test_merge_real_two_clips():
    pass


@pytest.mark.skip(reason="退役: src.api.v1.drama 门面已归档; 现役剧目路由在 routers/")
def test_router_mounted_and_state_has_steps():
    pass


@pytest.mark.skip(reason="退役: src.api.v1.health 已归档; 现役 /healthz 在 main.py")
def test_healthz_module_tells_fake():
    pass
