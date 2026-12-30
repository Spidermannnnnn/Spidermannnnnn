"""盘点「缺失值」：哪些配置没填、哪些业务数据是空的，分别卡住什么功能。

为什么要脚本而不是手抄一张表：配置项会变，缺失项也会变。跑一次就出
`docs/Missing-Values.md`，避免下次又靠记忆列清单、也避免把"有默认值所以
其实能用"的项误报成阻塞项。

用法（backend 目录下）：
    ..\\.venv\\Scripts\\python.exe scripts\\audit_missing_values.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import settings  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT.parent / "docs" / "Missing-Values.md"

# 配置项 → 用到它的功能。没列进来的算基础设施，不单独报阻塞。
FEATURES: dict[str, list[str]] = {
    "画面级模型审核（智谱/火山，二选一即可）": ["MODERATION_VISION_KEY", "VOLC_ARK_KEY"],
    "云端视频出片（ApiProvider）": ["VIDEO_API_BASE", "VIDEO_API_KEY"],
    "剧本生成": ["DEEPSEEK_API_KEY"],
    "通用 LLM 辅助": ["LLM_API_KEY", "LLM_API_URL"],
    "火山 TTS 音色": ["VOLC_ACCESS_KEY", "VOLC_SECRET_KEY", "VOLC_APPID"],
    "微信支付": ["WX_APPID", "WX_MCHID", "WX_SERIAL_NO", "WX_PRIVATE_KEY_PATH",
                 "WX_API_V3_KEY", "WX_PLATFORM_CERT_PATH", "WX_NOTIFY_URL"],
    "支付宝支付": ["ALIPAY_APP_ID", "ALIPAY_PRIVATE_KEY", "ALIPAY_PUBLIC_KEY", "ALIPAY_NOTIFY_URL"],
    "CDN 播放加速": ["CDN_BASE_URL", "PUBLIC_DOMAIN"],
}

HOW_TO_GET: dict[str, str] = {
    "MODERATION_VISION_KEY": "智谱 bigmodel.cn → 控制台 → API Keys → 新建（模型标准 API），便宜的走通方式：视觉模型 glm-4.6v-flash 输入输出全免费",
    "VOLC_ARK_KEY": "火山方舟控制台 → API Key 管理 → 新建（volcengine.com/product/ark），需同时配 VOLC_ARK_VISION_MODEL 接入点",
    "VOLC_ARK_VISION_MODEL": "方舟控制台 → 在线推理 → 创建视觉模型接入点，复制 endpoint ID（须支持图片输入）",
    "VIDEO_API_BASE": "视频模型网关地址（如方舟 /api/v3），与 VOLC_ARK_BASE 同源可复用",
    "VIDEO_API_KEY": "同上控制台的 API Key",
    "DEEPSEEK_API_KEY": "platform.deepseek.com → API Keys（base/model 已有默认值）",
    "LLM_API_KEY": "任意 OpenAI 兼容服务的 Key；LLM_API_URL 填 chat/completions 全地址",
    "VOLC_ACCESS_KEY": "火山控制台 → 访问控制 IAM → 密钥管理（语音合成用 AK/SK）",
    "VOLC_SECRET_KEY": "同上",
    "VOLC_APPID": "语音技术控制台 → 应用管理 → AppID",
    "WX_APPID": "微信支付商户平台 → 产品中心 → AppID 账号",
    "WX_MCHID": "商户平台首页商户号",
    "WX_SERIAL_NO": "商户平台 → API 安全 → 证书序列号",
    "WX_PRIVATE_KEY_PATH": "商户平台下载的 apiclient_key.pem 落盘路径",
    "WX_API_V3_KEY": "商户平台 → API 安全 → APIv3 密钥",
    "WX_PLATFORM_CERT_PATH": "商户平台下载的平台证书 wechatpay_*.pem 路径",
    "WX_NOTIFY_URL": "公网可访问的回调地址，如 https://your.domain/api/v1/pay/wx/notify",
    "ALIPAY_APP_ID": "支付宝开放平台 → 应用详情 → APPID",
    "ALIPAY_PRIVATE_KEY": "开放平台 → 密钥工具生成的应用私钥",
    "ALIPAY_PUBLIC_KEY": "开放平台 → 支付宝公钥",
    "ALIPAY_NOTIFY_URL": "公网回调地址",
    "CDN_BASE_URL": "CDN 控制台 → 域名管理，形如 https://cdn.your.domain",
    "PUBLIC_DOMAIN": "对外访问域名（播放地址签发用）",
}


def read_env() -> dict[str, str]:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def effective(name: str, env: dict[str, str]) -> str:
    if name in env:
        return env[name]
    return str(getattr(settings, name, "") or "")


def psql(sql: str) -> str:
    p = subprocess.run(
        [r"D:\Dowload\postgresql\bin\psql.exe", "-h", "127.0.0.1", "-p", "5434",
         "-U", "postgres", "-d", "dh_saas", "-A", "-F", "|", "-t", "-c", sql],
        capture_output=True, text=True, env={"PGPASSWORD": "root", "PATH": "", "SystemRoot": r"C:\Windows"},
    )
    return (p.stdout or p.stderr).strip()


def main() -> int:
    env = read_env()
    lines = ["# 缺失值与阻塞项盘点", "",
             "> 由 `backend/scripts/audit_missing_values.py` 生成，重跑即可刷新。", "",
             "> 拿到值后用 `backend/scripts/fill_keys.py` 一次写入并验活：", ">",
             "> `python scripts/fill_keys.py --volc-ark-key=xxx --volc-ark-vision-model=ep-xxx --verify --restart`", ""]

    # ---- 一、配置 ----
    lines += ["## 一、配置缺失（按功能归组）", "",
              "| 功能 | 缺失项 | 现状 | 去哪拿 |", "| --- | --- | --- | --- |"]
    blocked_features = 0
    for feat, keys in FEATURES.items():
        gaps = [k for k in keys if not effective(k, env)]
        if not gaps:
            continue
        blocked_features += 1
        how = "；".join(dict.fromkeys(HOW_TO_GET.get(k, "—") for k in gaps))
        lines.append(f"| {feat} | {', '.join(f'`{k}`' for k in gaps)} | 空 | {how} |")
    if blocked_features == 0:
        lines.append("| — | — | 全部已配置 | — |")

    # ---- 二、数据 ----
    drama = psql("SELECT count(*) FILTER (WHERE filing_no IS NULL OR filing_no=''), count(*) FROM drama;")
    counts = psql("SELECT (SELECT count(*) FROM prod_asset), (SELECT count(*) FROM prod_shot), "
                  "(SELECT count(*) FROM prod_timeline), (SELECT count(*) FROM bgm);")
    try:
        d_null, d_all = (int(x) for x in drama.split("|")[:2])
        na, ns, nt, nb = (int(x) for x in counts.split("|")[:4])
    except ValueError:
        d_null, d_all, na, ns, nt, nb = -1, -1, -1, -1, -1, -1

    lines += ["", "## 二、业务数据缺失", "",
              "| 数据 | 现状 | 影响 |", "| --- | --- | --- |",
              f"| 剧目备案号 | {d_null}/{d_all} 条为空 | 预审记 warn `no_filing_no`，上架前必须补齐 |",
              f"| 创作资产（角色/场景/道具/服装） | {na} 条 | 分镜无法引用角色 → 本地数字人没有参考图就出不了片 |",
              f"| 分镜 | {ns} 条 | 时间轴无素材可导出 |",
              f"| 时间轴 | {nt} 条 | 尚未配置转场/字幕/配乐 |",
              f"| 配乐库 `bgm` | {nb} 条 | 时间轴配乐轨只能手填外链，站内无曲库可选 |",
              "",
              "补数据：资产/分镜走 `POST /api/v1/production/assets|shots`，配乐走素材上传后填 `bgm.url`，"
              "备案号在剧目编辑里补。",
              ]

    # ---- 三、可选但缺 ----
    covered = {k for keys in FEATURES.values() for k in keys}
    empty = [k for k in env if env[k] == "" and k not in covered]
    lines += ["", "## 三、其余空值（不阻塞当前链路）", "",
              "、".join(f"`{k}`" for k in empty) if empty else "无", "",
              f"汇总：**{blocked_features} 项功能被配置卡住**，"
              f"**{len(empty)} 个非阻塞空值**（多为可选增强项）。", ""]

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"已生成 {OUT}")
    print(json.dumps({"blocked_features": blocked_features,
                      "drama_no_filing": f"{d_null}/{d_all}",
                      "assets": na, "shots": ns, "timelines": nt, "bgm": nb,
                      "empty_env_keys": len(empty)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
