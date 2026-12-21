from celery import shared_task
import asyncio
import contextlib
import os
from sqlalchemy import select

# 显式加载 celery 实例：@shared_task 必须绑定到配好 Redis broker 的默认 app，
# 否则会退回 Celery 内置的 amqp://localhost:5672 并报连接被拒绝。
from src.core.celery_app import celery  # noqa: F401  (set_default 在模块内执行)
from src.db.database import AsyncSessionLocal
from src.models.drama_render import DramaRenderTask
from src.core.topology import topological_sort, upstream_ids
from src.infer.edge_tts import tts_generate
from src.infer.musetalk import musetalk_infer
from src.infer.ffmpeg_merge import merge_video_audio, mix_bgm, concat_videos
from src.core.billing import release_render_minutes, settle_render_minutes
from src.core.task_events import publish_task_event
from src.core.storage import save_local_file
from datetime import datetime
import uuid

OUTPUT_DIR = "./output_drama"
TMP_DIR = "./tmp_render"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

# 历史不同来源写入的镜头/数字人节点 type 名碎片化，统一归一识别，避免静默落进空分支。
HUMAN_NODE_TYPES = {
    "digital_human", "avatar", "human", "talking_head",
    "digital-human", "digital-human-node",
}

# 现成视频素材: 直接拼, 不走 MuseTalk 口型驱动(原来混在 HUMAN 里,
# 会被当成"需配音的数字人"→ 要么报缺音频, 要么推理空转无输出)
MATERIAL_VIDEO_TYPES = {"shot", "video", "clip"}
TTS_NODE_TYPES = {"tts", "tts_node", "voice"}
BGM_NODE_TYPES = {"bgm", "bgm_music", "music"}
SCRIPT_NODE_TYPES = {"script", "prompt", "script_node"}
OUT_NODE_TYPES = {"render_out", "render", "push", "output"}


def _node_field(node: dict, *keys: str):
    """从节点 data 里按别名取第一个非空值（不同版本字段名不一致）。"""
    data = node.get("data") or {}
    for k in keys:
        v = data.get(k)
        if v not in (None, ""):
            return v
    return ""


def maybe_watermark(final_mp4: str, task_id: str) -> str:
    """渲染收尾：按配置给成片叠「AI 生成」标识。

    具体实现放在 src.core.video_watermark.watermark_after_render，
    那里不依赖 celery / infer 模块，可以单独测试；这里只做一次薄封装。
    """
    from src.core.video_watermark import watermark_after_render

    return watermark_after_render(final_mp4, task_id, OUTPUT_DIR)

@shared_task
def render_drama_flow(task_id: str, tenant_id: str, consume_minutes: float):
    try:
        asyncio.run(_render_with_clean_engine(task_id, tenant_id, consume_minutes))
    except BaseException as _exc:
        # 兜底: 任何异常都把状态落库 failed, 避免前端永远转圈
        import contextlib as _cl
        with _cl.suppress(Exception):
            import asyncio as _aio
            async def _mark_failed():
                from src.db.database import AsyncSessionLocal as _SL
                from sqlalchemy import select as _sel
                from src.models.drama_render import DramaRenderTask as _DT
                async with _SL() as _sess:
                    _r = await _sess.execute(_sel(_DT).where(_DT.task_id == task_id))
                    _t = _r.scalar_one_or_none()
                    if _t and _t.status in ("pending", "running"):
                        _t.status = "failed"
                        _t.error_msg = f"{type(_exc).__name__}: {_exc}"[:500]
                        await _sess.commit()
            asyncio.run(_mark_failed())
        raise


async def _render_with_clean_engine(task_id: str, tenant_id: str, consume_minutes: float):
    """每个任务一个全新事件循环 + 结束后销毁连接池。

    为什么必须销毁：Celery 每执行一个任务就 ``asyncio.run()`` 一次，事件循环是新的，
    但 SQLAlchemy 的 asyncpg 连接池是**模块级单例**，连接绑在**上一个已关闭的 loop** 上。
    不销毁就会出现 ``AttributeError: 'NoneType' object has no attribute 'send'``
    （第二个任务开始写 socket 时 loop 已经没了），表现为「第一个任务成功、后面全部卡住」。
    """
    try:
        await _render(task_id, tenant_id, consume_minutes)
    finally:
        from src.db.database import engine

        await engine.dispose()

async def _render(task_id: str, tenant_id: str, consume_minutes: float):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(DramaRenderTask).where(DramaRenderTask.task_id == task_id))
        task = res.scalar_one_or_none()
        if not task:
            return
        task.status = "running"
        await sess.commit()

    await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="running",
                             progress=0.0, name=task.name)

    try:
        graph = task.flow_graph
        node_list = topological_sort(graph)
        total = len(node_list)
        clip_paths = []
        bgm_tracks: list[dict] = []
        # 每个节点的产物（供下游节点取用）：{node_id: {"audio": ..., "video": ...}}
        outputs: dict[str, dict] = {}

        # ===== 前置校验: 需口型驱动的数字人节点必须有 TTS 上游 =====
        _TTS_DRIVEN = {'digital_human', 'avatar', 'human', 'talking_head', 'digital-human', 'digital-human-node'}
        _nodes_all = graph.get('nodes') or []
        _human_cnt = sum(1 for n in _nodes_all if str(n.get('type') or '').strip().lower() in _TTS_DRIVEN)
        _tts_cnt = sum(1 for n in _nodes_all if str(n.get('type') or '').strip().lower() in TTS_NODE_TYPES)
        if _human_cnt > 0 and _tts_cnt == 0:
            raise ValueError(
                f'流程里有 {_human_cnt} 个数字人节点, 但没有 TTS 节点。'
                '数字人需要配音才能驱动口型: 请添加一个 TTS 节点, 并连到数字人节点的上游'
            )
        # ===== 前置校验结束 =====

        for idx, node in enumerate(node_list):
            node_id = str(node["id"])
            node_type = str(node.get("type") or "").strip().lower()
            data = node.get("data") or {}
            tmp_prefix = os.path.join(TMP_DIR, f"{task_id}_{node_id}")
            outputs[node_id] = {}

            if node_type in SCRIPT_NODE_TYPES:
                pass
            elif node_type in TTS_NODE_TYPES:
                text = str(_node_field(node, "text", "dialogue", "line")).strip()
                if not text:
                    raise ValueError(f"TTS 节点 {node_id} 缺少配音文本")
                audio_out = tmp_prefix + ".mp3"
                await tts_generate(text=text, voice=_node_field(node, "voice", "voice_id"),
                                    out_path=audio_out)
                outputs[node_id]["audio"] = audio_out
            elif node_type in MATERIAL_VIDEO_TYPES:
                # 现成视频素材: 直接取路径入拼接队列, 不驱动口型
                import os as _os
                from urllib.parse import unquote as _uq, urlparse as _up
                _src = _node_field(node, "video", "url", "path", "src", "file", "video_url")
                _p = str(_src or "").strip()
                if _p.startswith("file://"):
                    _p = _uq(_up(_p).path)
                if not _p or not _os.path.exists(_p) or _os.path.getsize(_p) <= 0:
                    raise ValueError(
                        f"素材节点 {node_id}({node_type}) 的视频不存在或为空: {_src or '(未填)'}"
                    )
                clip_paths.append(_p)
                outputs[node_id] = {"video": _p}
            elif node_type in HUMAN_NODE_TYPES:
                # 音频优先取节点自带，其次取上游 TTS/音频节点产物
                audio_path = str(_node_field(node, "audio", "audio_url"))
                avatar_path = str(_node_field(node, "avatar", "avatar_url", "ref_img", "ref_image"))
                if not audio_path:
                    for up in upstream_ids(graph, node_id):
                        cand = outputs.get(up, {}).get("audio")
                        if cand:
                            audio_path = cand
                            break
                if not audio_path or not os.path.exists(str(audio_path)):
                    raise ValueError(f"数字人节点 {node_id} 找不到配音音频（上游没有 TTS 节点？）")
                if not avatar_path or not os.path.exists(str(avatar_path)):
                    raise ValueError(f"数字人节点 {node_id} 的人像素材不存在：{avatar_path}")
                vid_out = tmp_prefix + ".mp4"
                musetalk_infer(avatar_img_path=avatar_path, audio_path=audio_path,
                              out_video_path=vid_out)
                if not os.path.exists(vid_out) or os.path.getsize(vid_out) == 0:
                    raise ValueError(
                        f'数字人节点 {node_id} 推理未产出视频 (MuseTalk 可能失败, 检查人像素材与内存/页面文件)'
                    )
                outputs[node_id]['video'] = vid_out
            elif node_type in BGM_NODE_TYPES:
                # 只收集 BGM 素材，混音统一在拼接后做一次（逐段混音会叠加音量）
                bgm_file = str(data.get("bgm") or data.get("path") or data.get("src") or "")
                if bgm_file:
                    bgm_tracks.append({
                        "path": bgm_file,
                        "volume": float(data.get("volume") or 0.25),
                    })
            elif node_type in OUT_NODE_TYPES:
                pass

            progress = round((idx + 1) / total * 100, 2)
            async with AsyncSessionLocal() as s2:
                t = await s2.get(DramaRenderTask, task.id)
                t.progress = progress
                await s2.commit()
            await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="running",
                                     progress=progress, name=task.name)
            if (node_type in HUMAN_NODE_TYPES or node_type in MATERIAL_VIDEO_TYPES) \
                    and outputs[node_id].get("video"):
                clip_paths.append(outputs[node_id]["video"])

        final_mp4 = os.path.join(OUTPUT_DIR, f"{task_id}.mp4")
        concat_videos(clip_paths, final_mp4)

        # BGM：取第一个有效素材混一次，失败不阻断出片
        for track in bgm_tracks:
            bgm_path = str(track["path"])
            if not os.path.exists(bgm_path):
                print(f"[render] BGM 素材不存在，跳过：{bgm_path}")
                continue
            try:
                mixed = os.path.join(OUTPUT_DIR, f"{task_id}_bgm.mp4")
                final_mp4 = mix_bgm(final_mp4, bgm_path, mixed, volume=track["volume"])
                break
            except Exception as exc:  # noqa: BLE001
                print(f"[render] BGM 混音失败，保留原声版本：{exc}")

        # 合规收尾：叠 AI 标识（失败自动退回未叠标版本）
        final_mp4 = maybe_watermark(final_mp4, task_id)

        # 渲染成功，按实际用量结算（提交时已经预扣过，这里只补差额）
        await settle_render_minutes(tenant_id, task_id, consume_minutes, "短剧渲染成功")

        # 落片入桶（MinIO 不可用落本地），对外 url + 不可变指纹一并入库
        saved = await asyncio.to_thread(save_local_file, final_mp4, "render", "video/mp4")

        async with AsyncSessionLocal() as s2:
            t = await s2.get(DramaRenderTask, task.id)
            t.status = "success"
            t.progress = 100.0
            t.output_path = final_mp4
            t.output_url = saved["url"]
            t.sha256 = saved.get("sha256")
            t.file_size = saved.get("file_size")
            t.finished_at = datetime.utcnow()
            await s2.commit()
        await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="success",
                                 progress=100.0, name=task.name, output_path=final_mp4,
                                 finished_at=datetime.utcnow())

    except Exception as e:
        async with AsyncSessionLocal() as s2:
            t = await s2.get(DramaRenderTask, task.id)
            t.status = "failed"
            t.error_msg = str(e)
            t.finished_at = datetime.utcnow()
            await s2.commit()
        # 失败要把预扣的额度退回去（已结算的不退，函数内部自己判断）
        try:
            await release_render_minutes(tenant_id, task_id, f"渲染失败退还：{str(e)[:80]}")
        except Exception as exc:           # noqa: BLE001 —— 退款失败不能让原始异常被掩盖
            print(f"[render] 退还额度失败：{exc}")
        with contextlib.suppress(Exception):
            await publish_task_event(task_id=task_id, tenant_id=tenant_id, status="failed",
                                     progress=0.0, name=task.name, error_msg=str(e)[:200],
                                     finished_at=datetime.utcnow())
        raise e
