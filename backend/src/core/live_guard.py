import re
from urllib.parse import urlsplit
from fastapi import HTTPException

# 直播间名称：2-40 位中文/字母/数字/_-· ，尖括号引号一律毙（它会渲染进表格）
NAME_RE = re.compile(r'^[\u4e00-\u9fa5A-Za-z0-9_\-\u00b7 ]{2,40}$')
# 注意：create_live 现在是服务端 secrets.token_urlsafe(24) 发钥匙，
# 这个 KEY_RE 是给 gift_rank / stream / 将来改成前端传钥匙时备着的纵深
KEY_RE = re.compile(r'^[A-Za-z0-9_-]{8,128}$')
KEY_DENY = {"admin", "root", "test", "live", "hls", "api", "null", "none", "undefined"}

PLATFORMS = {"", "douyin", "kuaishou", "bilibili", "wechat", "weixin", "taobao", "unknown"}
MTX_HOSTS = {"127.0.0.1", "localhost", "192.168.18.204"}
MTX_PORTS = {8554, 8888, 8889, 1935}
SCHEMES = {"rtmp", "rtmps", "srt", "webrtc", "http", "https"}
_DANGER = ("..", "%2e", "\\", " ", "'", '"', ";", "`", "$", "\n", "\r", "\x00")


def guard_name(name) -> str:
    n = str(name or "").strip()
    if not n or not NAME_RE.match(n):
        raise HTTPException(400, "bad name: 2-40 位中文/字母/数字/_-· ，不许特殊符号")
    return n


def guard_key(stream_key) -> str:
    k = str(stream_key or "").strip()
    if not KEY_RE.match(k):
        raise HTTPException(400, "bad stream_key: 8-128 位字母数字/下划线/短横，不许斜杠点号")
    if k.lower() in KEY_DENY:
        raise HTTPException(400, "stream_key 保留字，换一个")
    return k


def guard_remark(remark) -> str:
    r = str(remark or "")
    if len(r) > 200:
        raise HTTPException(400, "remark too long: <=200")
    if any(ord(c) < 32 for c in r):
        raise HTTPException(400, "bad remark: 含控制字符")
    return r.replace("<", "＜").replace(">", "＞")


def guard_push_url(push_url, stream_key: str) -> str:
    if not push_url:
        return f"rtmp://127.0.0.1:8554/{stream_key}/{stream_key}"
    raw = str(push_url).strip()
    u = urlsplit(raw)
    if u.scheme.lower() not in SCHEMES:
        raise HTTPException(400, f"bad push_url scheme: {u.scheme}")
    if (u.hostname or "").lower() not in MTX_HOSTS:
        raise HTTPException(400, f"bad push_url host: {u.hostname}（只许推本地 mediamtx:8554）")
    if u.port not in MTX_PORTS:
        raise HTTPException(400, f"bad push_url port: {u.port}")
    if any(b in raw for b in _DANGER):
        raise HTTPException(400, "bad push_url: 含危险字符")
    return raw
