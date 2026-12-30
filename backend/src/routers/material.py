from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from src.core.auth import get_current_user
from src.db.database import AsyncSessionLocal
from src.models.material import Material
from sqlalchemy import select, delete, or_
from src.config import settings
from src.core.storage import delete_object_by_url, save_bytes
import os
import tempfile
import uuid
import io
import audioread
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/material", tags=["素材库｜Avatar｜BGM｜背景图｜标签搜索"])

BUCKET_MATERIAL = "material"


async def _audio_duration(data: bytes, suffix: str) -> float | None:
    """用 audioread 读时长。

    audioread 只接受**文件路径**（内部要调 ffmpeg 解析），传 BytesIO 会直接抛异常，
    所以落一个临时文件再读，读完删掉。
    """
    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix="." + suffix, delete=False) as tf:
            tf.write(data)
            path = tf.name
        with audioread.audio_open(path) as f:
            return round(float(f.duration), 2)
    except Exception as e:  # noqa: BLE001 —— 时长读不出来不该阻断上传
        logger.warning("读取音频时长失败: %s", e)
        return None
    finally:
        if path:
            try:
                os.remove(path)
            except OSError:
                pass

@router.post("/upload")
async def upload_material(
    name: str,
    material_type: str,
    category: str = None,
    tags: str = None,
    file: UploadFile = File(...),
    user = Depends(get_current_user)
):
    if material_type not in ("avatar", "bgm", "background"):
        raise HTTPException(400, "type只能是 avatar / bgm / background")
    suffix = file.filename.split(".")[-1].lower()
    allow_img = ["jpg", "jpeg", "png", "webp"]
    allow_audio = ["mp3", "wav"]
    if material_type in ("avatar", "background") and suffix not in allow_img:
        raise HTTPException(400, "图片仅支持 jpg/png/webp")
    if material_type == "bgm" and suffix not in allow_audio:
        raise HTTPException(400, "BGM仅支持 mp3/wav")

    obj_name = f"{material_type}/{uuid.uuid4().hex}.{suffix}"
    data = await file.read()
    if not data:
        raise HTTPException(400, "文件为空")
    duration = None
    if material_type == "bgm":
        duration = await _audio_duration(data, suffix)

    # 统一走存储层：MinIO 可用则入桶，不可用落本地 uploads 并回 /uploads 地址。
    # 不要在这里自己 new Minio 客户端——无超时的 SDK 调用在容器半死时会把请求挂死。
    saved = await run_in_threadpool(
        save_bytes, data, f"{uuid.uuid4().hex}.{suffix}", "material",
        file.content_type or "application/octet-stream",
    )
    url = saved["url"]

    async with AsyncSessionLocal() as session:
        mat = Material(
            name=name, material_type=material_type, category=category, tags=tags,
            url=url, duration=duration, file_size=len(data),
            user_id=user.id, tenant_id=getattr(user, "tenant_id", None)
        )
        session.add(mat)
        await session.commit()
        await session.refresh(mat)
    return {"msg":"上传成功", "item":_mat_row(mat)}

@router.get("/list")
async def material_list(
    material_type:str=None,
    keyword:str=Query(None),
    category:str=Query(None),
    tag:str=Query(None),
    page:int=1, size:int=20,
    user=Depends(get_current_user)
):
    async with AsyncSessionLocal() as session:
        stmt = select(Material).where(Material.user_id == user.id)
        if material_type:
            stmt = stmt.where(Material.material_type == material_type)
        if category:
            stmt = stmt.where(Material.category == category)
        if keyword:
            stmt = stmt.where(or_(Material.name.ilike(f"%{keyword}%"), Material.tags.ilike(f"%{keyword}%")))
        if tag:
            stmt = stmt.where(Material.tags.ilike(f"%{tag}%"))
        stmt = stmt.order_by(Material.id.desc()).offset((page-1)*size).limit(size)
        res = await session.execute(stmt)
        rows = res.scalars().all()
        return {"items": [_mat_row(m) for m in rows], "total": len(rows), "page": page, "size": size}


def _mat_row(m: Material) -> dict:
    return {
        "id": m.id,
        "name": m.name,
        "material_type": m.material_type,
        "category": m.category,
        "tags": m.tags,
        "url": m.url,
        "duration": m.duration,
        "file_size": m.file_size,
        "created_at": m.created_at.isoformat() if hasattr(m.created_at, "isoformat") else (
            str(m.created_at) if m.created_at else None),
    }

@router.post("/{mat_id}/meta")
async def update_meta(mat_id:int, category:str=None, tags:str=None, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(Material).where(Material.id == mat_id, Material.user_id == user.id)
        mat = await session.scalar(stmt)
        if not mat:
            raise HTTPException(404, "素材不存在")
        if category is not None:
            mat.category = category
        if tags is not None:
            mat.tags = tags
        await session.commit()
        return {"msg":"标签分类更新成功"}

@router.delete("/{mat_id}")
async def del_material(mat_id:int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(Material).where(Material.id == mat_id, Material.user_id == user.id)
        mat = await session.scalar(stmt)
        if not mat:
            raise HTTPException(404, "素材不存在")
        path = mat.url.split(f"{BUCKET_MATERIAL}/")[-1]
        try:
            await run_in_threadpool(delete_object_by_url, mat.url)
        except Exception as e:  # noqa: BLE001 —— 对象已不存在也要把库里的行删掉
            logger.warning("删除对象失败 %s: %s", path, e)
        await session.execute(delete(Material).where(Material.id == mat_id))
        await session.commit()
    return {"msg":"已删除"}
