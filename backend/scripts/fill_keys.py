"""把缺失的密钥写进 backend/.env，并可立即验活 + 重启服务。

用法：
    # 智谱（GLM-4.6V-Flash 视觉模型，输入输出全免费）
    python scripts/fill_keys.py --vision-key=xxx --check

    # 火山方舟
    python scripts/fill_keys.py --volc-ark-key=xxx --volc-ark-vision-model=ep-2026xxxx --check

    # 剧本生成文本模型（智谱 GLM-4.7-Flash 免费）
    python scripts/fill_keys.py --deepseek-api-key=sk-xxx

约定：
- 只改传入的键，其余行原样保留；键不存在则追加。
- 密钥在终端只打印掩码（前 4 后 4）。
- --check 用一张 64x64 测试图打一次视觉审核，确认 Key / base / model 三者都通。
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
SKIP = {"", "none", "your-domain", "your.domain"}
GLM_BASE = "https://open.bigmodel.cn/api/paas/v4"
GLM_MODEL = "glm-4.6v-flash"


def mask(v: str) -> str:
    if len(v) <= 8:
        return "*" * len(v)
    return f"{v[:4]}…{v[-4:]}({len(v)}字符)"


def load_env() -> dict[str, str]:
    data: dict[str, str] = {}
    if not ENV_PATH.exists():
        return data
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data


def write_env(updates: dict[str, str]) -> list[str]:
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    done: list[str] = []
    for i, line in enumerate(lines):
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        k = line.split("=", 1)[0].strip()
        if k in updates:
            lines[i] = f"{k}={updates[k]}"
            done.append(k)
    for k, v in updates.items():
        if k not in done:
            lines.append(f"{k}={v}")
            done.append(k)
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return done


def _test_image() -> str:
    from PIL import Image

    img = Image.new("RGB", (64, 64), (140, 140, 140))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def check_vision(base: str, key: str, model: str) -> int:
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": "你是内容安全审核员，只输出 JSON"},
            {"role": "user", "content": [
                {"type": "text", "text": "这是测试帧，按约定格式回答。"},
                {"type": "image_url", "image_url": {"url": _test_image()}},
            ]},
        ],
        "temperature": 0.1,
        "max_tokens": 64,
    }).encode("utf-8")
    url = base.rstrip("/") + "/chat/completions"
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    })
    print(f"  探测 POST {url}")
    print(f"  model={model}")
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            payload = json.loads(r.read().decode("utf-8"))
            text = payload.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"  HTTP {r.status} OK")
            print(f"  模型回复：{text[:200]!r}")
            print(f"  usage={payload.get('usage')}")
            return 0
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")[:800]
        print(f"  HTTP {e.code} FAIL  {text}")
        if e.code in (401, 403):
            print("  -> Key 无效或没权限，确认这把 key 是否属于「模型标准 API」。")
        if e.code == 404 or (e.code == 400 and "model" in text.lower()):
            print(f"  -> model={model} 不存在：到模型概览页确认编码（视觉免费模型应为 {GLM_MODEL}）。")
        return e.code
    except Exception as e:  # noqa: BLE001
        print(f"  FAIL  {type(e).__name__}: {e}")
        return -1


def check_text(base: str, key: str, model: str) -> int:
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "ping"}],
                       "max_tokens": 1}).encode("utf-8")
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    print(f"  探测 POST {base}/chat/completions  model={model}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.loads(r.read().decode("utf-8"))
            print(f"  HTTP {r.status} OK  usage={payload.get('usage')}")
            return 0
    except urllib.error.HTTPError as e:
        print(f"  HTTP {e.code} FAIL  {e.read().decode('utf-8', 'replace')[:600]}")
        return e.code
    except Exception as e:  # noqa: BLE001
        print(f"  FAIL  {type(e).__name__}: {e}")
        return -1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vision-key", help="智谱等 OpenAI 兼容视觉端点的 API Key")
    ap.add_argument("--vision-base", help=f"默认 {GLM_BASE}")
    ap.add_argument("--vision-model", help=f"默认 {GLM_MODEL}")
    ap.add_argument("--vision-provider", help="展示用名称，默认 zhipu")
    ap.add_argument("--volc-ark-key")
    ap.add_argument("--volc-ark-vision-model")
    ap.add_argument("--volc-ark-base")
    ap.add_argument("--deepseek-api-key")
    ap.add_argument("--video-api-base")
    ap.add_argument("--video-api-key")
    ap.add_argument("--check", action="store_true", help="写完后立刻发一次真实请求验活")
    args = ap.parse_args()

    mapping = {
        "MODERATION_VISION_KEY": args.vision_key,
        "MODERATION_VISION_BASE": args.vision_base,
        "MODERATION_VISION_MODEL": args.vision_model,
        "MODERATION_VISION_PROVIDER": args.vision_provider,
        "VOLC_ARK_KEY": args.volc_ark_key,
        "VOLC_ARK_VISION_MODEL": args.volc_ark_vision_model,
        "VOLC_ARK_BASE": args.volc_ark_base,
        "DEEPSEEK_API_KEY": args.deepseek_api_key,
        "VIDEO_API_BASE": args.video_api_base,
        "VIDEO_API_KEY": args.video_api_key,
    }
    updates = {k: v.strip() for k, v in mapping.items() if v and v.strip() not in SKIP}
    if not updates:
        print("没有传入任何要写入的值。示例：")
        print("  python scripts/fill_keys.py --vision-key=xxx --check")
        return 2

    env = load_env()
    written = write_env(updates)
    print(f"已写入 {ENV_PATH}：")
    for k in written:
        print(f"  {k} = {mask(updates[k])}")

    if not args.check:
        return 0

    merged = {**env, **updates}
    vkey = merged.get("MODERATION_VISION_KEY", "")
    if vkey:
        print("验活视觉审核端点：")
        return check_vision(merged.get("MODERATION_VISION_BASE") or GLM_BASE, vkey,
                            merged.get("MODERATION_VISION_MODEL") or GLM_MODEL)
    akey = merged.get("VOLC_ARK_KEY", "")
    if akey:
        print("验活火山方舟：")
        return check_text(merged.get("VOLC_ARK_BASE") or "https://ark.cn-beijing.volces.com/api/v3",
                          akey, merged.get("VOLC_ARK_VISION_MODEL") or "")
    print("验活跳过：视觉审核端点仍为空。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
