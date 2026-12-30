"""生成层 Provider 抽象。

为什么必须抽象：现在全项目只有 MuseTalk 一条本地链路（质量、时长、并发都被锁死），
头部厂商的差距在模型，不在工程。把生成能力收口成 Provider 后，模型可以替换：
  - mock   ：本地出样片，零成本、秒级，用于把整条生产线跑通与回归
  - local  ：现有 MuseTalk 链路（重，按需开启）
  - api    ：外部模型（Seedance / 可灵 / 万相），有 key 就能用

上层（分镜、计费、SSE、预审）完全不感知用的是哪家模型。
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.config import settings
from src.core import model_registry

logger = logging.getLogger(__name__)


# 注册表 task 标识 → Wan2 子进程 --task 取值
_WAN2_TASK_BY_MODEL = {
    "t2v": "t2v-5B",
    "i2v": "i2v-5B",
    "ti2v": "ti2v-5B",
}


def _wan2_task_for(model_id: str | None) -> str | None:
    """按模型 ID 解析 Wan2 任务类型；无匹配返回 None（沿用 settings.WAN2_TASK）。"""
    spec = model_registry.get_spec(model_id)
    if not spec or spec.provider_kind != "local_wan":
        return None
    return _WAN2_TASK_BY_MODEL.get(spec.task)


class ProviderUnavailable(RuntimeError):
    """该 provider 在当前环境不可用（缺 key、缺权重、被禁用）。"""


@dataclass
class ProviderResult:
    path: str
    provider: str
    duration: float
    meta: dict[str, Any] = field(default_factory=dict)


def _ffmpeg() -> str:
    """优先用配置的 FFMPEG_BIN；路径不存在时回退 PATH 中的 ffmpeg。

    各机器/容器里 ffmpeg 路径不同，硬编码路径一旦失效会让全部出片静默失败。
    """
    configured = getattr(settings, "FFMPEG_BIN", None) or os.getenv("FFMPEG_BIN", "")
    if configured:
        if Path(configured).exists() or shutil.which(configured):
            return configured
    return shutil.which("ffmpeg") or configured or "ffmpeg"


def _fetch_ref(url: str, dest: Path) -> bool:
    """把参考图取到本地：本地路径直接拷，本站对象走 MinIO，外链走 HTTP。

    三种来源都要支持，否则「资产里存的是一张外链图」时，本地链路会在最不该失败
    的地方失败（数字人没图可驱动）。
    """
    if not url:
        return False
    src = Path(url)
    if src.exists() and src.is_file():
        shutil.copyfile(src, dest)
        return True

    from src.core.storage import fetch_object_to

    if fetch_object_to(url, dest):
        return True

    if url.startswith(("http://", "https://")):
        try:
            import httpx

            with httpx.Client(timeout=60, follow_redirects=True) as client:
                r = client.get(url)
                r.raise_for_status()
                dest.write_bytes(r.content)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("[provider] 参考图下载失败 %s: %s", url[:80], exc)
    return False


def _normalize_even_dimensions(path: Path) -> None:
    """libx264/yuv420p 要求宽高均为偶数；奇数尺寸参考图会在图片序列转 MP4 阶段失败。

    只裁掉最右/最底 1 像素，不改构图比例；人脸 bbox 重新由 MuseTalk 关键点流程生成。
    """
    from PIL import Image

    with Image.open(path) as img:
        width, height = img.size
        even_width, even_height = width - (width % 2), height - (height % 2)
        if (even_width, even_height) == (width, height):
            return
        img.crop((0, 0, even_width, even_height)).save(path)


def _probe_duration(path: str) -> tuple[float, int, int]:
    try:
        from src.core.video_watermark import probe_video

        w, h, dur = probe_video(path)
        return float(dur), int(w), int(h)
    except Exception:  # noqa: BLE001
        return float(settings.__dict__.get("_default_dur", 0) or 0), 0, 0


def _free_ram_gb() -> float | None:
    """当前可用物理内存（GB）。拿不到就返回 None，不因此挡住出片。"""
    try:
        import psutil

        return psutil.virtual_memory().available / (1024 ** 3)
    except Exception:  # noqa: BLE001
        try:
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            stat = _MS()
            stat.dwLength = ctypes.sizeof(_MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return stat.ullAvailPhys / (1024 ** 3)
        except Exception:  # noqa: BLE001
            return None


class BaseProvider:
    name = "base"

    def available(self) -> tuple[bool, str]:
        return False, "未实现"

    def generate(
        self,
        *,
        prompt: str,
        duration: float,
        aspect: str = "9:16",
        quality: str = "draft",
        refs: list[str] | None = None,
        shot_id: int | None = None,
        dialogue: str = "",
        voice_id: str | None = None,
        model_id: str | None = None,
    ) -> ProviderResult:
        raise ProviderUnavailable(f"{self.name} 未实现 generate")


class MockProvider(BaseProvider):
    """本地样片：纯 ffmpeg 合成，不依赖任何模型。

    用途不是「出片」，是让整条生产线（预扣 → 渲染 → 落库 → SSE → 预审）在
    没有 GPU、没有外部 key 的机器上也能端到端跑起来。生产环境禁止使用。
    """

    name = "mock"

    def available(self) -> tuple[bool, str]:
        if settings.ENV.lower() in {"prod", "production"}:
            return False, "生产环境禁用 mock provider"
        ok = bool(shutil.which(_ffmpeg()) or Path(_ffmpeg()).exists())
        return ok, "ok" if ok else "ffmpeg 不可用"

    def _size(self, aspect: str) -> tuple[int, int]:
        return {
            "9:16": (540, 960),
            "16:9": (960, 540),
            "1:1": (720, 720),
            "4:5": (576, 720),
        }.get(aspect, (540, 960))

    def generate(self, *, prompt: str, duration: float, aspect: str = "9:16",
                 quality: str = "draft", refs: list[str] | None = None,
                 shot_id: int | None = None, dialogue: str = "",
                 voice_id: str | None = None, model_id: str | None = None) -> ProviderResult:
        ok, why = self.available()
        if not ok:
            raise ProviderUnavailable(why)

        w, h = self._size(aspect)
        dur = max(1.0, min(float(duration or 5.0), 30.0))
        out = Path(tempfile.gettempdir()) / f"prod_shot_{uuid.uuid4().hex}.mp4"

        # testsrc2 有动态画面，能验证「解码 + 时长 + 元数据」；纯色块没法确认编码是否正常
        cmd = [
            _ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate=24:duration={dur}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out),
        ]
        t0 = time.time()
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0 or not out.exists():
            raise RuntimeError(f"ffmpeg 合成失败: {proc.stderr.decode('utf-8', 'ignore')[:300]}")
        return ProviderResult(
            path=str(out), provider=self.name, duration=dur,
            meta={"width": w, "height": h, "elapsed": round(time.time() - t0, 2),
                  "prompt_len": len(prompt or ""),
                  "synthetic": True,
                  "label": "本地合成样片（非真实 AI 生成）"},
        )


class LocalProvider(BaseProvider):
    """本地数字人链路：台词 → edge-tts → MuseTalk → 镜头 mp4。

    这条链路是「零 API 成本」的交付底线：质量不如云端大模型，但数据不出本机、
    按秒几乎不要钱。真正出片时才走，所以默认关闭。
    """

    name = "local"
    def available(self) -> tuple[bool, str]:
        if not getattr(settings, "VIDEO_LOCAL_ENABLED", False):
            return False, "VIDEO_LOCAL_ENABLED=false（本地 MuseTalk 链路未开启）"
        try:
            from src.infer.musetalk import check_env

            info = check_env()
        except Exception as exc:  # noqa: BLE001
            return False, f"环境检查失败: {exc}"
        missing = info.get("missing_weights") if isinstance(info, dict) else None
        if missing:
            return False, "MuseTalk 权重缺失: " + "；".join(list(missing)[:2])
        if isinstance(info, dict) and not info.get("torch"):
            return False, "MuseTalk 环境缺少 torch"
        # 内存门槛：unet 结构 + 权重 + dwpose + CUDA 上下文同时驻留，4G 显存/16G 内存的机器
        # 常常在构建模型最后几 MB 时 OOM。这里提前挡掉，给运维一句人话而不是一段堆栈。
        free_gb = _free_ram_gb()
        need = float(getattr(settings, "VIDEO_LOCAL_MIN_FREE_GB", 6.0) or 0)
        if free_gb is not None and free_gb < need:
            return False, (f"可用内存 {free_gb:.1f}GB < 需要的 {need:.0f}GB，"
                           f"MuseTalk 会在加载 unet 时 OOM；先关掉 Docker/WSL/大内存应用")
        return True, "ok"

    def generate(self, *, prompt: str, duration: float, aspect: str = "9:16",
                 quality: str = "draft", refs: list[str] | None = None,
                 shot_id: int | None = None, dialogue: str = "",
                 voice_id: str | None = None, model_id: str | None = None) -> ProviderResult:
        ok, why = self.available()
        if not ok:
            raise ProviderUnavailable(why)
        if not refs:
            raise ProviderUnavailable("本地数字人需要角色正面参考图（资产 ref_images 至少 1 张）")

        work = Path(tempfile.gettempdir()) / f"prod_local_{uuid.uuid4().hex}"
        work.mkdir(parents=True, exist_ok=True)
        img = work / "avatar.png"
        if not _fetch_ref(refs[0], img):
            raise ProviderUnavailable(f"参考图无法获取: {refs[0][:80]}")
        _normalize_even_dimensions(img)

        # 没写台词就用提示词兜底：宁可读一句描述，也不让镜头空跑
        text = (dialogue or "").strip() or (prompt or "").strip()[:80]
        if not text:
            raise ProviderUnavailable("镜头没有台词也没有提示词，无法配音")
        wav = work / "tts.mp3"

        from src.infer.voice import tts_synthesize

        t0 = time.time()
        _tts_path, tts_engine = tts_synthesize(text, out_path=str(wav), voice=voice_id)
        tts_cost = round(time.time() - t0, 2)

        out = work / "shot.mp4"
        from src.infer.musetalk import musetalk_infer

        musetalk_infer(str(img), str(wav), str(out), timeout=900)
        if not out.exists():
            raise RuntimeError("MuseTalk 没有产出视频文件")

        dur, w, h = _probe_duration(str(out))
        return ProviderResult(
            path=str(out), provider=self.name, duration=dur or float(duration),
            meta={"width": w, "height": h, "tts_sec": tts_cost, "tts_engine": tts_engine,
                  "elapsed": round(time.time() - t0, 1), "text_len": len(text)},
        )


class Wan2LocalProvider(BaseProvider):
    """本地文生 / 图生视频：Wan2.2-5B（子进程链路）。

    与数字人 LocalProvider 的区别：这条是真正的扩散模型出片（文生视频 / 参考图生视频），
    不依赖口型对齐；权重未下载或显存/内存不足时 ``available()`` 明确报不可用。
    """

    name = "local_wan"

    def available(self) -> tuple[bool, str]:
        if not getattr(settings, "WAN2_ENABLED", False):
            return False, "WAN2_ENABLED=false（本地 Wan2.2 链路未开启）"
        try:
            from src.infer import wan2

            info = wan2.check_env()
        except Exception as exc:  # noqa: BLE001
            return False, f"环境检查失败: {exc}"
        missing = info.get("missing_weights") if isinstance(info, dict) else None
        if missing:
            return False, "Wan2.2 不可用: " + "；".join(list(missing)[:2])
        if isinstance(info, dict) and not info.get("torch"):
            return False, "Wan2.2 环境缺少 torch"
        return True, "ok"

    def generate(self, *, prompt: str, duration: float, aspect: str = "9:16",
                 quality: str = "draft", refs: list[str] | None = None,
                 shot_id: int | None = None, dialogue: str = "",
                 voice_id: str | None = None, model_id: str | None = None) -> ProviderResult:
        ok, why = self.available()
        if not ok:
            raise ProviderUnavailable(why)

        from src.infer import wan2

        work = Path(tempfile.gettempdir()) / f"prod_wan2_{uuid.uuid4().hex}"
        work.mkdir(parents=True, exist_ok=True)
        image = None
        if refs:
            img = work / "ref.png"
            if _fetch_ref(refs[0], img):
                _normalize_even_dimensions(img)
                image = str(img)

        out = work / "shot.mp4"
        t0 = time.time()
        wan2.wan2_infer(
            prompt=prompt, image=image, out_path=str(out),
            aspect=aspect, duration=duration,
            task=_wan2_task_for(model_id),
        )
        if not out.exists():
            raise RuntimeError("Wan2.2 没有产出视频文件")

        dur, w, h = _probe_duration(str(out))
        return ProviderResult(
            path=str(out), provider=self.name, duration=dur or float(duration),
            meta={"width": w, "height": h, "elapsed": round(time.time() - t0, 1),
                  "task": settings.WAN2_TASK, "text_len": len(prompt or "")},
        )


class ApiProvider(BaseProvider):
    """云端视频模型（火山方舟 Seedance，异步任务链路）。

    协议：``POST {base}/contents/generations/tasks`` 提交 → 拿任务 ID →
    ``GET {base}/contents/generations/tasks/{id}`` 轮询到 ``succeeded`` →
    从 ``content.video_url`` 下载 MP4。无 base/key 明确报不可用。

    参考图约束：方舟服务端只能拉公网可达的 `http(s)` 图；本站 `/uploads`、
    `/storage` 或本地路径服务端取不到，这类素材当前退化为文生视频（meta.ref=False）。
    要图生视频需先把参考图放到公网/TOS 可访问位置，再把外链传进 refs。
    """

    name = "api"

    def _base(self) -> str:
        return (settings.VIDEO_API_BASE or settings.VOLC_ARK_BASE or "").rstrip("/")

    def _key(self) -> str:
        return settings.VIDEO_API_KEY or settings.VOLC_ARK_KEY or ""

    def available(self) -> tuple[bool, str]:
        if not self._base() or not self._key():
            return False, "未配置 VIDEO_API_BASE / VIDEO_API_KEY（可复用 VOLC_ARK_KEY）"
        return True, "ok"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key()}", "Content-Type": "application/json"}

    @staticmethod
    def _ratio(aspect: str) -> str:
        return {
            "9:16": "9:16", "16:9": "16:9", "1:1": "1:1",
            "4:5": "3:4", "4:3": "4:3",
        }.get(aspect or "", "adaptive")

    def generate(self, *, prompt: str, duration: float, aspect: str = "9:16",
                 quality: str = "draft", refs: list[str] | None = None,
                 shot_id: int | None = None, dialogue: str = "",
                 voice_id: str | None = None, model_id: str | None = None) -> ProviderResult:
        ok, why = self.available()
        if not ok:
            raise ProviderUnavailable(why)

        import httpx

        content: list[dict[str, Any]] = [{"type": "text", "text": (prompt or "").strip()}]
        ref_url = next(
            (r for r in (refs or [])
             if isinstance(r, str) and r.startswith(("http://", "https://"))),
            None,
        )
        if ref_url:
            content.append({"type": "image_url", "image_url": {"url": ref_url},
                            "role": "reference_image"})

        max_dur = float(getattr(settings, "SHOT_MAX_DURATION_SEC", 30) or 30)
        payload = {
            "model": model_id or settings.VIDEO_API_MODEL,
            "content": content,
            "ratio": self._ratio(aspect),
            "resolution": settings.VIDEO_API_RESOLUTION,
            "duration": min(max(float(duration or 5.0), 1.0), max_dur),
            "watermark": bool(settings.VIDEO_API_WATERMARK),
        }
        if settings.VIDEO_API_GENERATE_AUDIO:
            payload["generate_audio"] = True

        t0 = time.time()
        with httpx.Client(timeout=30) as client:
            # 1) 提交异步任务
            r = client.post(self._base() + "/contents/generations/tasks",
                            json=payload, headers=self._headers())
            r.raise_for_status()
            task_id = (r.json() or {}).get("id")
            if not task_id:
                raise RuntimeError(f"云端未返回任务 ID: {r.text[:200]}")

            # 2) 轮询任务状态
            deadline = time.time() + float(settings.VIDEO_POLL_TIMEOUT)
            status = ""
            data: dict[str, Any] = {}
            while time.time() < deadline:
                time.sleep(max(1.0, float(settings.VIDEO_POLL_INTERVAL)))
                pr = client.get(self._base() + f"/contents/generations/tasks/{task_id}",
                                headers=self._headers())
                pr.raise_for_status()
                data = pr.json() or {}
                status = data.get("status", "")
                if status == "succeeded":
                    break
                if status in ("failed", "expired", "cancelled"):
                    err = data.get("error") or data.get("message") or status
                    raise RuntimeError(f"云端视频任务 {status}: {str(err)[:200]}")
            if status != "succeeded":
                raise ProviderUnavailable(
                    f"云端视频任务超时（>{settings.VIDEO_POLL_TIMEOUT}s）task={task_id}")

            video_url = (data.get("content") or {}).get("video_url") or data.get("video_url")
            if not video_url:
                raise RuntimeError(f"云端成功但未返回 video_url: {str(data)[:200]}")

            # 3) 下载产物到临时文件
            out = Path(tempfile.gettempdir()) / f"prod_shot_{uuid.uuid4().hex}.mp4"
            with client.stream("GET", video_url) as resp:
                resp.raise_for_status()
                with open(out, "wb") as fh:
                    for chunk in resp.iter_bytes():
                        fh.write(chunk)

        dur, w, h = _probe_duration(str(out))
        return ProviderResult(
            path=str(out), provider=self.name, duration=dur or float(payload["duration"]),
            meta={"model": payload["model"], "task_id": task_id,
                  "width": w, "height": h, "ref": bool(ref_url),
                  "elapsed": round(time.time() - t0, 1), "text_len": len(prompt or "")},
        )


_REGISTRY: dict[str, BaseProvider] = {
    "mock": MockProvider(),
    "local": LocalProvider(),
    "local_wan": Wan2LocalProvider(),
    "api": ApiProvider(),
}


_HEALTH_TTL_SEC = float(os.environ.get("PROVIDER_HEALTH_TTL_SEC", "300"))
_health_cache: tuple[float, dict[str, dict[str, Any]]] | None = None
_health_lock = threading.Lock()
_health_warming = False


def _probe_all() -> dict[str, dict[str, Any]]:
    """真的跑一遍探测。local 的 available() 要起子进程 import torch（冷启动 7~120 秒），
    所以这个函数只许在后台线程或预热阶段调用，不能直接塞进请求路径。"""
    out: dict[str, dict[str, Any]] = {}
    for name, p in _REGISTRY.items():
        try:
            ok, why = p.available()
        except Exception as exc:  # noqa: BLE001
            ok, why = False, f"探测异常: {exc}"
        out[name] = {"available": ok, "reason": why}
    return out


def _refresh_async() -> None:
    """后台刷新健康缓存，不占请求线程；已有一个在跑就不重复起。"""
    global _health_warming
    with _health_lock:
        if _health_warming:
            return
        _health_warming = True
    logger.info("provider 健康探测开始（后台线程，不阻塞请求）")

    def _run() -> None:
        global _health_cache, _health_warming
        t0 = time.monotonic()
        try:
            out = _probe_all()
            _health_cache = (time.monotonic(), out)
            logger.info("provider 健康探测完成 %.1fs %s", time.monotonic() - t0,
                        {k: v["available"] for k, v in out.items()})
        except Exception:  # noqa: BLE001
            logger.exception("provider 健康探测失败")
        finally:
            with _health_lock:
                _health_warming = False

    threading.Thread(target=_run, name="provider-health-warm", daemon=True).start()


def warm_health_async() -> None:
    """进程启动时预热一次：把 local 首次 import torch 的 7~120 秒挪出用户请求路径。"""
    _refresh_async()


def provider_health(refresh: bool = False) -> dict[str, dict[str, Any]]:
    """谁能出片、为什么不能出片。

    local 的 available() 会起子进程 import torch 并初始化 CUDA，单次 4~6 秒（本机实测，
    冷盘首次更慢），所以这里的策略是「stale-while-revalidate」：

      1. 缓存新鲜（< TTL，默认 300 秒）→ 直接返回
      2. 缓存过期 → 立刻返回旧值，同时后台刷新（用户不会因为探测而等）
      3. 从没探测过 → 当场同步探测一次（启动预热后基本走不到这条路）

    refresh=True 强制同步重探（运维/测试用）。
    """
    global _health_cache

    if refresh:
        out = _probe_all()
        _health_cache = (time.monotonic(), out)
        return out

    now = time.monotonic()
    if _health_cache is not None:
        fresh = (now - _health_cache[0]) < _HEALTH_TTL_SEC
        if not fresh:
            _refresh_async()
        return _health_cache[1]

    out = _probe_all()
    _health_cache = (time.monotonic(), out)
    return out


def resolve_provider(name: str | None = None) -> BaseProvider:
    """auto 的解析顺序：本地 Wan2.2（扩散出片）→ 本地 MuseTalk（数字人口播）
    → api（云端）→ mock（仅开发）。

    顺序不能反：云端成本高两个数量级，auto 先走 api 会让每个套餐都倒贴。
    云端只能用显式 ``provider="api"`` 触发，并按秒单独计费。
    """
    key = (name or settings.MODEL_BACKEND or settings.VIDEO_PROVIDER or "auto").lower()
    if key != "auto":
        p = _REGISTRY.get(key)
        if not p:
            raise ProviderUnavailable(f"未知 provider: {key}")
        ok, why = p.available()
        if ok:
            return p
        if settings.ENV.lower() in {"prod", "production"}:
            raise ProviderUnavailable(f"{key} 不可用: {why}")
        # 开发/演示环境：显式指定但没就绪时兜底，让页面流程能跑完。
        if key == "api":
            fb = _REGISTRY["mock"]
        else:
            local_wan_ok = _REGISTRY["local_wan"].available()[0]
            local_ok = _REGISTRY["local"].available()[0]
            fb = (_REGISTRY["local_wan"] if local_wan_ok else
                  _REGISTRY["local"] if local_ok else _REGISTRY["mock"])
        logger.warning("provider %s 不可用（%s），已兜底到 %s", key, why, fb.name)
        return fb

    for candidate in ("local_wan", "local", "api"):
        p = _REGISTRY[candidate]
        if p.available()[0]:
            return p
    if settings.ENV.lower() not in {"prod", "production"} and getattr(settings, "ALLOW_MOCK_PROVIDER", False):
        logger.warning("所有 provider 不可用，兜底到 MOCK（产物为合成样片，仅用于开发自测）")
        return _REGISTRY["mock"]
    raise ProviderUnavailable("没有任何可用 provider：请配置 VIDEO_API_BASE/VIDEO_API_KEY 或开启本地模型链路，或显式设 ALLOW_MOCK_PROVIDER=true（仅开发）")


__all__ = [
    "BaseProvider", "MockProvider", "LocalProvider", "Wan2LocalProvider", "ApiProvider",
    "ProviderResult", "ProviderUnavailable", "resolve_provider", "provider_health",
]
