"""探测同一把智谱 Key 下各视觉模型的可用性与错误码。

仅输出脱敏结果：不打印 API Key；成功时展示模型回复摘要和 usage。
用法：
    .venv\Scripts\python.exe scripts\probe_vision_models.py
"""
from __future__ import annotations

import base64
import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
BASE = "https://open.bigmodel.cn/api/paas/v4"
MODELS = [
    "glm-4.6v-flash",
    "glm-4.1v-thinking-flash",
    "glm-4.1v-thinking-flashx",
    "glm-4.6v-flashx",
    "glm-4.6v",
    "glm-5.3-flash",
    "glm-5.3-flashx",
]


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def test_image() -> str:
    from PIL import Image

    img = Image.new("RGB", (64, 64), (140, 140, 140))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def probe(key: str, model: str) -> None:
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "只回答：ok"},
                        {"type": "image_url", "image_url": {"url": test_image()}},
                    ],
                }
            ],
            "temperature": 0.1,
            "max_tokens": 16,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/chat/completions",
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            payload = json.loads(r.read().decode("utf-8"))
            text = payload.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"  {model:<32} HTTP {r.status} OK  reply={text[:40]!r} usage={payload.get('usage')}")
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")[:300]
        print(f"  {model:<32} HTTP {e.code} FAIL {text}")
    except Exception as e:  # noqa: BLE001
        print(f"  {model:<32} ERR {type(e).__name__}: {e}")


def main() -> int:
    env = load_env()
    key = env.get("MODERATION_VISION_KEY", "")
    if not key:
        print("MODERATION_VISION_KEY 为空")
        return 2
    for model in MODELS:
        probe(key, model)
    return 0


if __name__ == "__main__":
    sys.exit(main())
