"""验证「免费版视觉审核」整条链路：不依赖真 Key，靠本地桩端点。

覆盖 5 个分支（全部要真发 HTTP、真带 base64 图）：
  1. 没配 key            -> (None,..)  上层记 unverified，不假装通过
  2. risk=none           -> True       放行
  3. risk=medium         -> False      建议人工复核
  4. risk=high           -> False      拒绝
  5. key 不对(401)        -> None + moderation_api_error
  6. 端点连不上           -> None + moderation_api_error

用法：
    cd E:\\Project\\ai_drama_saas\\backend
    E:\\Project\\ai_drama_saas\\.venv\\Scripts\\python.exe scripts\\test_moderation_free_path.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from src.config import settings  # noqa: E402
from src.core import volc_moderation  # noqa: E402

IMG = ROOT / "uploads" / "avatars" / "linwan.png"
PY = sys.executable
MOCK = ROOT / "scripts" / "mock_vision_endpoint.py"

passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = ""):
    global passed, failed
    if cond:
        passed += 1
        print(f"[PASS] {name} {detail}")
    else:
        failed += 1
        print(f"[FAIL] {name} {detail}")


def set_profile(*, key: str, base: str):
    settings.MODERATION_VISION_KEY = key
    settings.MODERATION_VISION_BASE = base
    settings.MODERATION_VISION_MODEL = "glm-4.6v-flash"
    settings.MODERATION_VISION_PROVIDER = "mock"
    settings.VOLC_ARK_KEY = ""


def start_mock(port: int, risk: str) -> subprocess.Popen:
    p = subprocess.Popen([PY, str(MOCK), "--port", str(port), "--risk", risk],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for _ in range(60):
        try:
            urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/chat/completions", data=b"{}",
                headers={"Content-Type": "application/json"}, method="POST"), timeout=1)
            return p
        except urllib.error.HTTPError:
            return p  # 401 说明已经在服务了
        except Exception:
            time.sleep(0.15)
    return p


mocks = []
try:
    if not IMG.exists():
        print(f"[FAIL] 找不到测试图片 {IMG}")
        sys.exit(2)

    proxies = {}
    for port, risk in ((9931, "none"), (9932, "medium"), (9933, "high"), (9934, "deny")):
        proxies[risk] = start_mock(port, risk)
        mocks.append(proxies[risk])
    print("mock endpoints up:", ", ".join(f"{r}:{p.pid}" for r, p in proxies.items()))
    print("")

    # 1) 没 key
    set_profile(key="", base="http://127.0.0.1:9931/v1")
    ok, why = volc_moderation.configured()
    r = volc_moderation.audit_frames([str(IMG)])
    check("no key -> configured False", not ok, "| " + why[:40])
    check("no key -> audit returns None", r[0] is None, f"| got {r[0]}")

    # 2/3/4) 三种判定
    for risk, want_passed, want_code in (("none", True, ""),
                                         ("medium", False, "moderation_review"),
                                         ("high", False, "moderation_blocked")):
        port = {"none": 9931, "medium": 9932, "high": 9933}[risk]
        set_profile(key="mock-key-123", base=f"http://127.0.0.1:{port}/v1")
        ok, _ = volc_moderation.configured()
        p, labels, issues = volc_moderation.audit_frames([str(IMG), str(IMG)])
        codes = [i.get("code") for i in issues]
        check(f"risk={risk} -> configured True", ok)
        check(f"risk={risk} -> passed={want_passed}", p is want_passed, f"| passed={p} labels={labels}")
        if want_code:
            check(f"risk={risk} -> issue {want_code}", want_code in codes, f"| {codes}")
        else:
            check(f"risk={risk} -> 无告警", issues == [], f"| {issues}")

    # 5) 端点返回 401（key 类型不对 / 被拒）
    set_profile(key="bad-key-type", base="http://127.0.0.1:9934/v1")
    p, _, issues = volc_moderation.audit_frames([str(IMG)])
    check("401 -> None + moderation_api_error",
          p is None and any(i.get("code") == "moderation_api_error" for i in issues),
          f"| passed={p} issues={[i.get('code') for i in issues]}")

    # 6) 端点连不上
    set_profile(key="whatever", base="http://127.0.0.1:9999/v1")
    p, _, issues = volc_moderation.audit_frames([str(IMG)])
    check("endpoint down -> None + moderation_api_error",
          p is None and any(i.get("code") == "moderation_api_error" for i in issues),
          f"| passed={p} issues={[i.get('code') for i in issues]}")

finally:
    for m in mocks:
        m.terminate()

print("")
print(f"RESULT: {'ALL GREEN' if failed == 0 else 'PROBLEMS'}  pass={passed} fail={failed}")
sys.exit(0 if failed == 0 else 1)
