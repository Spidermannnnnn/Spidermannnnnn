"""本地 OpenAI 兼容的视觉审核「假端点」，只用于链路验证，不参与生产。

为什么要有它：真实审核要一把智谱/方舟的 Key（只能你本人注册），
但「Key 到手之后链路能不能通」这件事不该等 Key —— 用这个桩把
`audit_frames()` 的请求格式、鉴权头、返回解析、判定分支全跑一遍，
等真 Key 到了就只剩「把 401 变成 200」这一件事。

用法:
    python scripts/mock_vision_endpoint.py --port 9931 --risk none
    python scripts/mock_vision_endpoint.py --port 9932 --risk high

它会校验:
  - 必须有 Authorization: Bearer <key>
  - payload 里 model / messages / image_url(data:image/...) 齐全
并把校验结果写回 reason，方便一眼看出客户端有没有写错。
"""
from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    risk = "none"
    seen: list[dict] = []

    def log_message(self, fmt, *args):  # 静音，避免污染调用方输出
        return

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}

        auth = self.headers.get("Authorization") or ""
        model = payload.get("model") or ""
        msgs = payload.get("messages") or []
        images = 0
        for m in msgs:
            content = m.get("content")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        url = (part.get("image_url") or {}).get("url") or ""
                        if url.startswith("data:image/"):
                            images += 1

        problems = []
        if Handler.risk == "deny":
            problems.append("deny mode: 强制拒绝鉴权（模拟 key 类型不对）")
        if not auth.startswith("Bearer ") or not auth[7:].strip():
            problems.append("missing Authorization Bearer key")
        if not model:
            problems.append("missing model")
        if not msgs:
            problems.append("missing messages")
        if images == 0:
            problems.append("no image_url data uri")

        if problems:
            body = {"error": {"code": "1001", "message": "; ".join(problems)}}
            self.send_response(401)
        else:
            verdict = {
                "risk": Handler.risk,
                "labels": [] if Handler.risk == "none" else ["mock_" + Handler.risk],
                "reason": f"mock verdict risk={Handler.risk} model={model} images={images}",
            }
            body = {
                "id": "mock-1",
                "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant",
                                                    "content": json.dumps(verdict, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
            self.send_response(200)

        out = json.dumps(body, ensure_ascii=False).encode()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9931)
    ap.add_argument("--risk", default="none", choices=["none", "low", "medium", "high", "deny"])
    args = ap.parse_args()
    Handler.risk = args.risk
    print(f"mock vision endpoint on http://127.0.0.1:{args.port}/v1  risk={args.risk}", flush=True)
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
