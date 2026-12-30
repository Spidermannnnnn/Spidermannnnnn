# -*- coding: utf-8 -*-
"""刀200 · 成片双写：本地盘必落，MinIO(8080)能落就落，落不着不吭声退化。对外 sink(out_abs, tag) -> dict"""
import os, io, logging, uuid
LOG = logging.getLogger("src.core.sink200")
END  = os.environ.get("AIDRAMA_MINIO_ENDPOINT", "127.0.0.1:8080")
AK   = os.environ.get("AIDRAMA_MINIO_AK", "minioadmin")
SK   = os.environ.get("AIDRAMA_MINIO_SK", "minioadmin")
BUCK = os.environ.get("AIDRAMA_MINIO_BUCKET", "aidrama")
SEC  = os.environ.get("AIDRAMA_MINIO_SECURE", "false").lower() in ("1","true","yes")

def sink(out_abs, tag):
    r = {"local": out_abs, "minio": None, "url": None}
    try:
        from minio import Minio
        c = Minio(END, access_key=AK, secret_key=SK, secure=SEC)
        if not c.bucket_exists(BUCK):
            c.make_bucket(BUCK); LOG.info("[刀200] 桶 %s 建了", BUCK)
        obj = f"drama/{tag}/drama_ep01.mp4"
        c.fput_object(BUCK, obj, out_abs, content_type="video/mp4")
        r["minio"] = f"{BUCK}/{obj}"
        r["url"] = f"/media/{tag}/drama_ep01.mp4"   # 静态仍走本地mount，MinIO那份当备份/将来切CDN
        LOG.info("[刀200] ★8080那位干活了 -> %s", r["minio"])
    except Exception as e:
        LOG.warning("[刀200] MinIO落不进去(%s) -> 只留本地，链路不堵", repr(e)[:110])
    return r
