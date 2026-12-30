"""火山视觉审核回归：协议解析 + 结论映射 + 未配置时的 unverified。

真调火山需要一个 AK 和已开通的视觉模型 endpoint（VOLC_ARK_KEY / VOLC_ARK_VISION_MODEL）。
没有 key 时用本地假网关把「请求构造 → 响应解析 → 预审结论」整条链路跑一遍，
保证换成真 key 只是换地址，不改代码。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PASS, FAIL = [], []
VERDICTS: list[str] = []
LAST_REQ: dict = {}


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        LAST_REQ.update(body)
        verdict = json.loads(VERDICTS.pop(0)) if VERDICTS else {"risk": "none", "labels": [], "reason": "干净"}
        payload = {"choices": [{"message": {"content": json.dumps(verdict, ensure_ascii=False)}}]}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode())

    def log_message(self, *a):  # 静音
        pass


def main() -> int:
    from src.config import settings
    from src.core.content_moderation import moderate_video
    from src.core.volc_moderation import _parse, configured, provider_name

    tmp = Path(tempfile.mkdtemp(prefix="volc_"))
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "testsrc2=s=720x1280:d=3", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", str(tmp / "ok.mp4")], check=True)

    # ---- 1. 未配置：必须 unverified，而不是"通过" ----
    settings.MODERATION_VISION_KEY = ""
    settings.MODERATION_VISION_BASE = ""
    settings.MODERATION_VISION_MODEL = ""
    settings.MODERATION_VISION_PROVIDER = "none"
    settings.VOLC_ARK_KEY = ""
    settings.VOLC_ARK_VISION_MODEL = ""
    check("未配置时 configured() 为假", configured()[0] is False, configured()[1])
    r = moderate_video(str(tmp / "ok.mp4"))
    check("未配置 → passed 为 None", r.passed is None, str(r.passed))
    check("未配置 → 记 moderation_unverified",
          any(i["code"] == "moderation_unverified" for i in r.issues),
          str([i["code"] for i in r.issues]))

    # ---- 2. 解析层：脏输出也要能兜住 ----
    check("解析纯 JSON", _parse('{"risk":"high","labels":["porn"],"reason":"裸露"}')["risk"] == "high")
    check("解析代码块包裹", _parse('```json\n{"risk":"none"}\n```')["risk"] == "none")
    check("解析夹带说明文字", _parse('结论如下：{"risk":"medium","labels":["ad"]} 完毕')["risk"] == "medium")
    check("不可解析时降为 medium", _parse("完全不是 JSON")["risk"] == "medium")

    # ---- 3. 假网关：high → major ----
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    settings.VOLC_ARK_BASE = f"http://127.0.0.1:{port}"
    settings.VOLC_ARK_KEY = "fake-key"
    settings.VOLC_ARK_VISION_MODEL = "fake-vision-endpoint"
    check("配置后 configured() 为真", configured()[0] is True)

    VERDICTS.append(json.dumps({"risk": "high", "labels": ["violent"], "reason": "画面出现血腥内容"},
                               ensure_ascii=False))
    r = moderate_video(str(tmp / "ok.mp4"))
    check("high → 审核不通过", r.passed is False, str(r.passed))
    check("high → provided=True", r.provided is True)
    check("high → major moderation_blocked",
          any(i["code"] == "moderation_blocked" and i["level"] == "major" for i in r.issues),
          str([i["code"] for i in r.issues]))
    check("请求带 model", LAST_REQ.get("model") == "fake-vision-endpoint", str(LAST_REQ.get("model")))
    msgs = LAST_REQ.get("messages") or []
    check("system 提示词是审核员", "内容安全审核员" in (msgs[0]["content"] if msgs else ""), "")
    parts = (msgs[1]["content"] if len(msgs) > 1 else [])
    imgs = [p for p in parts if p.get("type") == "image_url"]
    check("每帧以 data URI 提交", len(imgs) == 3 and
          all(p["image_url"]["url"].startswith("data:image/jpeg;base64,") for p in imgs), f"{len(imgs)} 帧")

    # ---- 4. medium → warn（进人工复核，不直接拒）----
    VERDICTS.append(json.dumps({"risk": "medium", "labels": ["ad"], "reason": "画面存在大字广告"},
                               ensure_ascii=False))
    r = moderate_video(str(tmp / "ok.mp4"))
    check("medium → warn moderation_review",
          any(i["code"] == "moderation_review" and i["level"] == "warn" for i in r.issues),
          str([i["code"] for i in r.issues]))

    # ---- 5. none → 通过 ----
    VERDICTS.append(json.dumps({"risk": "none"}))
    r = moderate_video(str(tmp / "ok.mp4"))
    check("none → 通过", r.passed is True and not r.issues, str(r.issues))

    # ---- 5.5 通用视觉端点（智谱 GLM 免费模型）走同一条链路 ----
    settings.VOLC_ARK_KEY = ""
    settings.VOLC_ARK_VISION_MODEL = ""
    settings.MODERATION_VISION_BASE = f"http://127.0.0.1:{port}"
    settings.MODERATION_VISION_KEY = "fake-glm-key"
    settings.MODERATION_VISION_MODEL = "glm-4.6v-flash"
    settings.MODERATION_VISION_PROVIDER = "zhipu"
    check("视觉端点 configured() 为真", configured()[0] is True, configured()[1])
    check("provider_name 报 zhipu", provider_name() == "zhipu", provider_name())
    VERDICTS.append(json.dumps({"risk": "none"}))
    r = moderate_video(str(tmp / "ok.mp4"))
    check("视觉端点 none → 通过", r.passed is True and not r.issues, str(r.issues))
    check("视觉端点用 GLM 模型", LAST_REQ.get("model") == "glm-4.6v-flash", str(LAST_REQ.get("model")))

    # ---- 6. 网关异常 → warn，不当成通过 ----
    settings.MODERATION_VISION_KEY = ""
    settings.MODERATION_VISION_BASE = ""
    settings.MODERATION_VISION_MODEL = ""
    settings.MODERATION_VISION_PROVIDER = "none"
    settings.VOLC_ARK_KEY = "fake-key"
    settings.VOLC_ARK_VISION_MODEL = "fake-vision-endpoint"
    settings.VOLC_ARK_BASE = "http://127.0.0.1:1"
    r = moderate_video(str(tmp / "ok.mp4"))
    check("网关不可达 → warn 且 passed=None",
          r.passed is None and any(i["code"] == "moderation_api_error" for i in r.issues),
          f"{r.passed} {[i['code'] for i in r.issues]}")

    srv.shutdown()
    print(f"\n通过 {len(PASS)} / 失败 {len(FAIL)}")
    if FAIL:
        print("失败项:", FAIL)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
