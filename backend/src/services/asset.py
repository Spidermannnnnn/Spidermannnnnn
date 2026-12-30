import os
import uuid
from src.config import settings
from src.utils.minio_client import minio_upload, get_public_url
from fastapi import UploadFile
import logging

logger = logging.getLogger(__name__)

async def upload_asset(file: UploadFile, category: str = "other"):
    """
    素材上传：图片/音频
    category: image / audio / bgm / avatar
    """
    ext = os.path.splitext(file.filename)[1].lower()
    file_id = uuid.uuid4().hex
    object_name = f"{category}/{file_id}{ext}"
    local_tmp = f"./tmp/asset/{file_id}{ext}"
    os.makedirs("./tmp/asset", exist_ok=True)

    with open(local_tmp, "wb") as f:
        f.write(await file.read())

    await minio_upload(local_tmp, settings.MINIO_BUCKET_ASSETS, object_name)
    os.remove(local_tmp)
    return {
        "asset_id": file_id,
        "url": get_public_url(settings.MINIO_BUCKET_ASSETS, object_name),
        "category": category,
        "origin_name": file.filename
    }
