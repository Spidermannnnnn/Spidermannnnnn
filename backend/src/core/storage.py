"""文件存储工具：优先存 MinIO，MinIO 不可用时落本地 uploads 目录，保证开发环境可用"""
import asyncio
import contextlib
import hashlib
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import UploadFile

from src.config import settings

LOCAL_BASE_URL = "/uploads"


def hash_bytes(data: bytes) -> str:
    """字节流 sha256（十六进制）。"""
    return hashlib.sha256(data).hexdigest()


def hash_file(path: str | Path, chunk: int = 1 << 20) -> str:
    """分块计算文件 sha256，避免大文件一次性进内存。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def file_size(path: str | Path) -> int:
    return Path(path).stat().st_size


def local_storage_dir() -> Path:
    """本地兜底目录：默认锚定 ``backend/uploads``（与静态挂载同源），不可写再退临时目录。

    历史问题：原先用相对路径 ``uploads``，解析依赖进程工作目录；一旦后端不是从
    ``backend/`` 目录启动，落盘目录与 StaticFiles 挂载目录就会指向两处，导致
    ``/uploads/**`` 404。这里以源码位置为基准解析绝对路径，并允许 ``UPLOAD_DIR``
    环境变量显式覆盖。
    """
    backend_dir = Path(__file__).resolve().parent.parent.parent
    env_dir = os.getenv("UPLOAD_DIR")
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir).resolve())
    candidates.append(backend_dir / "uploads")
    candidates.append(Path(tempfile.gettempdir()).resolve() / "dh_saas_uploads")
    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            return path
        except Exception:  # noqa: BLE001
            continue
    raise RuntimeError("找不到可写的上传目录")


LOCAL_DIR = local_storage_dir()


def make_minio_client(endpoint=None, access_key=None, secret_key=None, secure=None, **kw):
    """给历史模块用的兼容工厂：构造出来一律带短超时 + 有限重试。

    项目里散落着 8~10 处 `Minio(...)` 直接构造，默认 urllib3 在 503 上会重试到
    分钟级。这些模块（worker、tts_asr_task、render_task…）只要被调到一次，
    又没有超时，就会把 Celery 任务或接口挂死——统一从这里建客户端。
    """
    from minio import Minio
    from urllib3 import PoolManager, Retry, Timeout

    http_client = PoolManager(
        num_pools=4, maxsize=10,
        timeout=Timeout(connect=2.0, read=10.0),
        retries=Retry(total=1, backoff_factor=0.2, status_forcelist=[500, 502, 503, 504],
                      respect_retry_after_header=False),
    )
    resolved_access_key = access_key if access_key is not None else settings.MINIO_ACCESS_KEY
    resolved_secret_key = secret_key if secret_key is not None else settings.MINIO_SECRET_KEY
    if not resolved_access_key or not resolved_secret_key:
        resolved_access_key = None
        resolved_secret_key = None

    return Minio(
        endpoint if endpoint is not None else settings.MINIO_ENDPOINT,
        access_key=resolved_access_key,
        secret_key=resolved_secret_key,
        secure=settings.MINIO_SECURE if secure is None else secure,
        http_client=http_client,
        **kw,
    )


def _minio_client():
    """统一入口（等价于 make_minio_client()，保留旧名以免改动调用方）。"""
    return make_minio_client()


_REACH = {"ok": False, "ts": 0.0}
_REACH_TTL = 15.0  # 秒


def _minio_reachable(timeout: float = 1.0) -> bool:
    """先探测 MinIO 端口，未启动时直接走本地存储，避免连接超时拖慢上传。

    带 15 秒缓存：播放地址签发会在每个请求里调用它，如果每次都建一次 TCP
    连接，几千 QPS 下光是握手就能把连接数打满。

    运维开关 ``MINIO_ENABLED=false``：容器半死（端口通但写入一律 503）时，
    探测只能证明「端口活着」，每次上传还要白等一次失败，直接把开关关掉更省事。
    """
    if not getattr(settings, "MINIO_ENABLED", True):
        return False
    import socket
    import time

    now = time.time()
    if now - _REACH["ts"] < _REACH_TTL:
        return _REACH["ok"]

    endpoint = settings.MINIO_ENDPOINT
    host, _, port = endpoint.partition(":")
    port = int(port or (443 if settings.MINIO_SECURE else 80))
    try:
        with socket.create_connection((host, port), timeout=timeout):
            _REACH.update(ok=True, ts=now)
            return True
    except OSError:
        _REACH.update(ok=False, ts=now)
        return False


def _safe_name(filename: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower() or ".bin"
    return f"{uuid.uuid4().hex}{ext}"


def save_upload(file: UploadFile, subdir: str = "material") -> dict:
    """保存上传文件，返回 {url, bucket, file_key}"""
    name = _safe_name(file.filename)

    # 1) 尝试 MinIO（先探测端口，不通直接跳过）
    if _minio_reachable():
        try:
            client = _minio_client()
            bucket = settings.MINIO_BUCKET
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
            file_key = f"{subdir}/{name}"
            file.file.seek(0)
            client.put_object(
                bucket_name=bucket,
                object_name=file_key,
                data=file.file,
                length=-1,
                part_size=10 * 1024 * 1024,
                content_type=file.content_type or "application/octet-stream",
            )
            return {
                "url": f"{settings.MINIO_PUBLIC_BASE.rstrip('/')}/{bucket}/{file_key}",
                "bucket": bucket,
                "file_key": file_key,
            }
        except Exception as e:  # noqa: BLE001
            print(f"[storage] MinIO 上传失败，改用本地存储: {e}")

    # 2) 本地兜底
    target_dir = LOCAL_DIR / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / name
    file.file.seek(0)
    with open(target, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {
        "url": f"{LOCAL_BASE_URL}/{subdir}/{name}",
        "bucket": "local",
        "file_key": f"{subdir}/{name}",
    }


def save_bytes(data: bytes, filename: str, subdir: str = "material",
               content_type: str = "application/octet-stream") -> dict:
    """内存字节流入库：MinIO 可用则入桶，不可用落本地 uploads。"""
    import io as _io

    class _FakeUpload:
        def __init__(self):
            self.filename = filename
            self.content_type = content_type
            self.file = _io.BytesIO(data)

    return save_upload(_FakeUpload(), subdir)


def save_local_file(path: str | Path, subdir: str = "watermark", content_type: str = "video/mp4") -> dict:
    """把一个已存在的本地文件存入 MinIO（不可用时落本地），返回 {url, bucket, file_key, sha256, file_size}。

    与 save_upload 的区别：入参是磁盘上的文件而不是 UploadFile，用于导出/合成的成片。
    落片指纹（sha256）与体积（file_size）随 url 一并入库；库里只存 url+sha256+size，
    不存可执行路径之外的冗余副本。
    """
    src = Path(path)
    if not src.exists():
        raise RuntimeError(f"待保存文件不存在：{src}")
    name = f"{uuid.uuid4().hex}{src.suffix or '.bin'}"
    digest = hash_file(src)
    size = file_size(src)

    if _minio_reachable(timeout=2.0):
        try:
            client = _minio_client()
            # 成片放素材桶，和现有 /storage/drama-assets 的公开读取策略保持一致
            bucket = settings.MINIO_BUCKET_ASSETS
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
            file_key = f"{subdir}/{name}"
            client.fput_object(bucket, file_key, str(src), content_type=content_type)
            return {
                "url": f"{settings.MINIO_PUBLIC_BASE.rstrip('/')}/{bucket}/{file_key}",
                "bucket": bucket,
                "file_key": file_key,
                "sha256": digest,
                "file_size": size,
            }
        except Exception as e:  # noqa: BLE001
            print(f"[storage] MinIO 保存失败，改用本地存储: {e}")

    target_dir = LOCAL_DIR / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / name
    shutil.copyfile(src, target)
    return {
        "url": f"{LOCAL_BASE_URL}/{subdir}/{name}",
        "bucket": "local",
        "file_key": f"{subdir}/{name}",
        "sha256": digest,
        "file_size": size,
    }


def parse_object_ref(url: str) -> tuple[str, str] | None:
    """把本站存储地址解析成 (bucket, object_key)；不是 MinIO 地址则返回 None。

    兼容三种写法：
      /storage/<bucket>/<key>                            （前端/接口对外地址）
      http://<minio 域名>/<bucket>/<key>                 （反代后的域名直链）
      http://127.0.0.1:9005/<bucket>/<key>               （MinIO API 直链，本地调试常用）
    """
    from urllib.parse import unquote, urlparse

    if not url:
        return None
    raw = url.strip()
    base = settings.MINIO_PUBLIC_BASE.rstrip("/") or "/storage"

    path = None
    if raw.startswith(base + "/"):
        path = raw[len(base):]
    else:
        try:
            u = urlparse(raw)
        except ValueError:
            return None
        if not u.scheme or not u.netloc:
            return None
        host, _, port = u.netloc.partition(":")
        endpoint_host, _, endpoint_port = settings.MINIO_ENDPOINT.partition(":")
        if (host, port) != (endpoint_host, endpoint_port or "80"):
            return None
        path = u.path

    parts = [p for p in unquote(path or "").split("/") if p]
    if len(parts) < 2:
        return None
    bucket = parts[0]
    # 本项目所有自有桶（成片可能落在 drama-output / drama-video，不能只认两个）
    allowed = {
        settings.MINIO_BUCKET,
        settings.MINIO_BUCKET_ASSETS,
        settings.MINIO_BUCKET_RENDER,
        settings.MINIO_BUCKET_SCRIPT,
        settings.MINIO_BUCKET_BGM,
        settings.MINIO_BUCKET_VIDEO,
        settings.MINIO_BUCKET_AUDIO,
    }
    if bucket not in allowed:
        return None
    return bucket, "/".join(parts[1:])


def local_path_for_url(url: str) -> Path | None:
    """把本站存储地址映射成本机文件路径（本地兜底写入的文件必须能被下游读到）。

    MinIO 不可用时 ``save_local_file`` 会把成片落到 ``uploads/<subdir>/<name>``，
    写库的 url 是 ``/uploads/shots/xxx.mp4``。导出/审核/抽帧这些下游如果不认这个
    形式，就会出现「出片成功但导出报素材无法获取」——这是环境退化时的真故障链。
    """
    if not url:
        return None
    if url.startswith(LOCAL_BASE_URL + "/"):
        p = LOCAL_DIR / url[len(LOCAL_BASE_URL) + 1:]
        return p if p.is_file() else None
    p = Path(url)
    if p.is_absolute() and p.is_file():
        return p
    return None


def fetch_object_to(url: str, dest: str | Path) -> bool:
    """把本站对象（MinIO 或本地兜底）取到本地路径；取不到返回 False。"""
    src = local_path_for_url(url)
    target = Path(dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    if src is not None:
        if Path(src).resolve() == target.resolve():
            return True
        try:
            shutil.copyfile(src, target)
            return True
        except Exception as e:  # noqa: BLE001
            print(f"[storage] 复制本地对象失败 {src}: {e}")
            return False
    ref = parse_object_ref(url)
    if not ref or not _minio_reachable(timeout=2.0):
        return False
    bucket, key = ref
    try:
        client = _minio_client()
        client.fget_object(bucket, key, str(target))
        return True
    except Exception as e:  # noqa: BLE001
        print(f"[storage] 从 MinIO 取对象失败 {bucket}/{key}: {e}")
        return False


def delete_object_by_url(url: str) -> bool:
    """按存储地址删除对象：本地兜底文件直接删，MinIO 对象走 remove_object。"""
    local = local_path_for_url(url)
    if local is not None:
        with contextlib.suppress(OSError):
            os.remove(local)
            return True
        return False
    ref = parse_object_ref(url)
    if not ref or not _minio_reachable(timeout=2.0):
        return False
    bucket, key = ref
    try:
        _minio_client().remove_object(bucket, key)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"[storage] 删除 MinIO 对象失败 {bucket}/{key}: {e}")
        return False


def init_minio_bucket_sync():
    """同步版建桶：MinIO SDK 全是阻塞调用（urllib3），必须放在线程里跑。

    之前是 async def 里直接调 SDK：MinIO 半死不活时 event loop 被同步 IO 堵住，
    连 asyncio.wait_for 都无法打断，App 就卡在 startup 永远不监听端口。
    """
    try:
        if not _minio_reachable():
            print("[storage] MinIO 不可达，跳过建桶，使用本地存储兜底")
            return
        client = _minio_client()
        import json as _json

        # 所有经 nginx /storage/ 直连 MinIO 对外暴露的桶，统一幂等设公开只读；
        # 写入仍由后端带凭据完成。策略要对「已存在」的桶也重设一次，否则老桶匿名读会 403/404。
        public_buckets = [
            settings.MINIO_BUCKET,
            settings.MINIO_BUCKET_ASSETS,
            settings.MINIO_BUCKET_RENDER,
            settings.MINIO_BUCKET_SCRIPT,
            settings.MINIO_BUCKET_BGM,
            settings.MINIO_BUCKET_VIDEO,
            settings.MINIO_BUCKET_AUDIO,
        ]
        for bucket in public_buckets:
            if not bucket:
                continue
            created = False
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
                created = True
                print(f"[storage] MinIO 桶 {bucket} 已创建")
            policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": ["*"]},
                        "Action": ["s3:GetObject"],
                        "Resource": [f"arn:aws:s3:::{bucket}/*"],
                    }
                ],
            }
            client.set_bucket_policy(bucket, _json.dumps(policy))
            print(f"[storage] MinIO 桶 {bucket} 公开只读策略已设置（{'新建' if created else '已存在'}）")
    except Exception as e:  # noqa: BLE001
        print(f"[storage] 初始化 MinIO 桶失败: {e}")


async def init_minio_bucket():
    """启动时幂等初始化默认 MinIO 桶；MinIO 未启动则静默跳过，走本地兜底存储。

    阻塞 IO 丢线程，外层只等 5 秒：MinIO 挂了也不能把 API 卡在 startup。
    """
    await asyncio.to_thread(init_minio_bucket_sync)
