"""用真实审核提示词探测视觉模型返回结构与 JSON 解析结果。

用法：
    .venv\\Scripts\\python.exe scripts\\probe_audit_prompt.py glm-4.1v-thinking-flash
"""
from __future__ import annotations

import base64
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.volc_moderation import SYSTEM_PROMPT, _parse  # noqa: E402

ENV_PATH = ROOT / ".env"
DEFAULT_IMAGE = ROOT / "uploads" / "avatars" / "linwan.png"
BASE = "https://open.bigmodel.cn/api/paas/v4"


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def main() -> int:
    model = sys.argv[1] if len(sys.argv) > 1 else "glm-4.1v-thinking-flash"
    image = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_IMAGE
    env = load_env()
    key = env.get("MODERATION_VISION_KEY", "")
    if not key:
        print("MODERATION_VISION_KEY 为空")
        return 2
    if not image.exists():
        print(f"测试图不存在: {image}")
        return 2

    data_uri = "data:image/jpeg;base64," + base64.b64encode(image.read_bytes()).decode()
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": [
                    {"type": "text", "text": "以下是同一镜头按时间顺序抽取的帧。"},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ]},
            ],
            "temperature": 0.1,
            "max_tokens": 300,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/chat/completions",
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} FAIL {e.read().decode('utf-8', 'replace')[:500]}")
        return e.code
    except Exception as e:  # noqa: BLE001
        print(f"ERR {type(e).__name__}: {e}")
        return 1

    msg = payload.get("choices", [{}])[0].get("message", {})
    print(f"model={model}")
    print(f"usage={payload.get('usage')}")
    print(f"message_keys={list(msg.keys())}")
    print(f"reasoning={str(msg.get('reasoning_content', ''))[:120]!r}")
    content = msg.get("content", "")
    print(f"content={str(content)[:600]!r}")
    print(f"parse={_parse(content)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
