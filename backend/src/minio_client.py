from minio import Minio
from src.config import settings
from src.core.storage import make_minio_client

minio_client = make_minio_client(
    settings.MINIO_ENDPOINT,
    access_key=settings.MINIO_ACCESS_KEY,
    secret_key=settings.MINIO_SECRET_KEY,
    secure=settings.MINIO_SECURE
)

def init_minio_bucket():
    buckets = [
        settings.MINIO_BUCKET,
        settings.MINIO_BUCKET_RENDER,
        settings.MINIO_BUCKET_SCRIPT,
        settings.MINIO_BUCKET_BGM
    ]
    for b in buckets:
        if not minio_client.bucket_exists(b):
            minio_client.make_bucket(b)
            print(f"MinIO bucket created: {b}")