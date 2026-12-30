from minio import Minio
from minio.error import S3Error
from src.core.settings import settings
import io
from src.core.storage import make_minio_client

class MinioClient:
    def __init__(self):
        self.client = make_minio_client(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE
        )
        self.bucket = settings.MINIO_BUCKET

    def ensure_bucket(self):
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def put_object(self, file_name: str, data: io.BytesIO, length: int, content_type: str):
        self.ensure_bucket()
        self.client.put_object(
            bucket_name=self.bucket,
            object_name=file_name,
            data=data,
            length=length,
            content_type=content_type
        )
        return f"{settings.MINIO_PUBLIC_BASE.rstrip('/')}/{self.bucket}/{file_name}"

    def remove_object(self, file_name: str):
        try:
            self.client.remove_object(self.bucket, file_name)
        except S3Error:
            pass

minio_client = MinioClient()
