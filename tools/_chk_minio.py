import asyncio, os
from minio import Minio
from minio.error import S3Error
eps=[("9000-minioadmin","http://127.0.0.1:9000","minioadmin","minioadmin123"),
     ("9000-dramaadmin","http://127.0.0.1:9000","dramaadmin","Minio@Pass")]
for name,ep,ak,sk in eps:
    try:
        c=Minio("127.0.0.1:9000",access_key=ak,secret_key=sk,secure=False)
        bs=[b.name for b in c.list_buckets()]
        print(f"  [{name}] OK buckets={bs}")
        for b in ("drama-assets",):
            try:
                n=len(list(c.list_objects(b,recursive=True)))
                print(f"      bucket {b}: exists, objects={n}")
            except S3Error as e:
                print(f"      bucket {b}: {e.code}")
    except Exception as e:
        print(f"  [{name}] FAIL {type(e).__name__}: {str(e)[:120]}")
