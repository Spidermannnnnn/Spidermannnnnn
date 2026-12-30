from minio import Minio
from src.config import settings
from src.core.storage import make_minio_client

mc = make_minio_client(
    settings.MINIO_ENDPOINT.replace("http://", "").replace("https://", ""),
    access_key=settings.MINIO_ACCESS_KEY,
    secret_key=settings.MINIO_SECRET_KEY,
    secure=settings.MINIO_SECURE
)

class BytesBuf:
    def __init__(self, data: bytes):
        self._data = data
    def read(self):
        return self._data
    def seek(self, x):
        pass

async def upload_bytes(object_name: str, data: bytes, content_type: str):
    mc.put_object(
        bucket_name=settings.MINIO_BUCKET,
        object_name=object_name,
        data=BytesBuf(data),
        length=len(data),
        content_type=content_type
    )
    return f"{settings.MINIO_ENDPOINT}/{settings.MINIO_BUCKET}/{object_name}"
