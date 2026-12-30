import requests
import uuid
from src.core.settings import settings

class MediaMTXClient:
    def __init__(self):
        # ★ 9997 是管理口，那个框第138轮点名了 —— 先绑死 127.0.0.1，明早再补 readUser/readPass
        self.api_url = "http://127.0.0.1:9997"

    def create_stream(self, stream_name: str, stream_key: str | None = None):
        # ★ 明早的统一口子：key 由外面（live.py 的 token_urlsafe(24)）塞进来，
        #   这里兜底才自己生一个，免得跟库里 live_stream.stream_key 对不上成两套链
        if not stream_key:
            stream_key = str(uuid.uuid4())
        _auth = "dramapusher:DrmaPush_8554_x9K2@"
        rtmp_push = f"rtmp://{_auth}127.0.0.1:8554/{stream_name}/{stream_key}"
        rtmp_play = f"rtmp://{_auth}127.0.0.1:8554/{stream_name}/{stream_key}"
        hls_play  = f"http://127.0.0.1:8888/{stream_name}/{stream_key}/index.m3u8"
        return {
            "stream_key": stream_key,
            "rtmp_push": rtmp_push,
            "rtmp_play": rtmp_play,
            "hls_play": hls_play,
        }

    def list_streams(self):
        try:
            # ★ 原来那句 /v1/hls/streams 是条死路，永远走 except 返回 [] —— 换成 v3
            resp = requests.get(f"{self.api_url}/v3/paths/list", timeout=3)
            return resp.json().get("items", [])
        except Exception:
            return []

mmtx = MediaMTXClient()
