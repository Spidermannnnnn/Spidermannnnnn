from minio import Minio
from src.config import settings
import logging
from src.core.storage import make_minio_client

logger = logging.getLogger(__name__)

def init_minio_buckets():
    """自动初始化全部业务桶：material、render、script、bgm"""
    client = make_minio_client(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE
    )
    bucket_list = [
        settings.MINIO_BUCKET,
        settings.MINIO_BUCKET_RENDER,
        settings.MINIO_BUCKET_SCRIPT,
        settings.MINIO_BUCKET_BGM
    ]
    for bucket_name in bucket_list:
        try:
            if not client.bucket_exists(bucket_name):
                client.make_bucket(bucket_name)
                logger.info(f"✅ MinIO bucket created: {bucket_name}")
            else:
                logger.info(f"ℹ️ MinIO bucket already exists: {bucket_name}")
        except Exception as e:
            logger.error(f"❌ Bucket {bucket_name} init failed: {str(e)}")
            raise
    return client