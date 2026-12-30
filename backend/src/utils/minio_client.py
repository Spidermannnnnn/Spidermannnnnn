from minio import Minio
from src.config import settings
from src.core.storage import make_minio_client

# 全局单例 minio client
minio_client = make_minio_client(
    settings.MINIO_ENDPOINT,
    access_key=settings.MINIO_ACCESS_KEY,
    secret_key=settings.MINIO_SECRET_KEY,
    secure=settings.MINIO_SECURE
)