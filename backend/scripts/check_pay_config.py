"""支付商户参数体检（本地校验，不发起任何真实下单）

用法（工作目录必须是 backend，否则会读错 .env）：
    cd E:\\Project\\ai_drama_saas\\backend
    ..\\.venv\\Scripts\\python.exe scripts\\check_pay_config.py

它做四件事：
1. 打印当前 PAY_PROVIDER 与是否允许 mock；
2. 按 wxpay / alipay 逐项校验环境变量格式与密钥文件（RSA 能否加载、位数、证书序列号是否与 WX_SERIAL_NO 一致、
   证书 CN 里的商户号是否与 WX_MCHID 一致——这三条是微信官方报「商户证书序列号有误」的首要排查点）；
3. 检查 notify_url 是否为公网 https（微信/支付宝都拒绝 127.0.0.1 与 http）；
4. 给出每个缺失项该去哪个后台页面取。

注意：本脚本不联网、不下单，不会产生任何真实交易。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402

from src.config import settings  # noqa: E402

OK, WARN, ERR = "  [OK]  ", "  [警告]", "  [缺失]"
problems: list[str] = []


def ok(msg: str) -> None:
    print(OK, msg)


def warn(msg: str) -> None:
    print(WARN, msg)


def err(msg: str, hint: str = "") -> None:
    print(ERR, msg)
    if hint:
        print("         →", hint)
    problems.append(msg)


def mask(v: str, keep: int = 6) -> str:
    if not v:
        return "(空)"
    return v if len(v) <= keep * 2 else f"{v[:keep]}...{v[-keep:]}"


def check_url_https(name: str, url: str, required: bool) -> None:
    if not url:
        if required:
            err(f"{name} 未填", "必须是公网可访问的 https 地址，例如 https://api.your-domain.com/api/v1/pay_callback/wxpay/callback")
        else:
            warn(f"{name} 未填（回调可能收不到，建议补上）")
        return
    if not url.startswith("https://"):
        err(f"{name} 不是 https：{url}", "微信/支付宝回调地址必须 https")
    elif any(h in url for h in ("127.0.0.1", "localhost", ":8000")):
        warn(f"{name} 指向本机/内网：{url}（生产环境网关无法回调，需用域名或内网穿透）")
    else:
        ok(f"{name} = {url}")


def check_wxpay() -> None:
    print("\n【微信支付 v3 · Native 扫码】")
    check_url_https("WX_NOTIFY_URL", settings.WX_NOTIFY_URL, required=True)

    if not settings.WX_APPID:
        err("WX_APPID 未填", "= 你的应用 ID。公众号/小程序后台「开发 → 开发管理 → 开发设置 → AppID」；APP 支付看开放平台移动应用详情")
    else:
        ok(f"WX_APPID = {settings.WX_APPID}")

    if not settings.WX_MCHID:
        err("WX_MCHID 未填", "= 商户号（10 位数字）。商户平台 pay.weixin.qq.com → 账户中心 → 商户信息 → 微信支付商户号")
    elif not (settings.WX_MCHID.isdigit() and len(settings.WX_MCHID) == 10):
        err(f"WX_MCHID 格式可疑：{settings.WX_MCHID}（应为 10 位纯数字）")
    else:
        ok(f"WX_MCHID = {settings.WX_MCHID}")

    # 序列号
    if not settings.WX_SERIAL_NO:
        err("WX_SERIAL_NO 未填", "= 商户 API 证书序列号。商户平台 → 账户中心 → API 安全 → 商户 API 证书 → 管理证书 可看；或 openssl x509 -in apiclient_cert.pem -noout -serial")
    else:
        serial = settings.WX_SERIAL_NO.strip().upper()
        if not all(c in "0123456789ABCDEF" for c in serial) or len(serial) < 16:
            err(f"WX_SERIAL_NO 格式可疑：{serial}（应为证书序列号的十六进制串）")
        else:
            ok(f"WX_SERIAL_NO = {mask(serial, 8)}")

    # 私钥文件
    key_path = (settings.WX_PRIVATE_KEY_PATH or "").strip()
    if not key_path:
        err("WX_PRIVATE_KEY_PATH 未填", "= 商户 API 私钥 apiclient_key.pem 的绝对路径。用「证书工具」生成时保存下来的私钥文件")
        return
    p = Path(key_path)
    if not p.is_absolute():
        err(f"WX_PRIVATE_KEY_PATH 必须是绝对路径：{key_path}")
    if not p.exists():
        err(f"私钥文件不存在：{p}", "确认路径，注意别把 apiclient_key.pem 改名或挪走")
        return
    try:
        key = serialization.load_pem_private_key(p.read_bytes(), password=None)
        bits = key.key_size
        ok(f"私钥可加载：{p.name}（RSA {bits} 位）")
        if bits != 2048:
            warn(f"私钥长度 {bits} 位，微信要求 2048 位 RSA")
    except Exception as exc:  # noqa: BLE001
        err(f"私钥无法解析：{exc}", "文件可能被改坏/加密，重新从证书工具导出")
        return

    # 证书交叉校验（序列号 ↔ 商户号）
    cand = p.parent / "apiclient_cert.pem"
    if cand.exists():
        try:
            cert = x509.load_pem_x509_certificate(cand.read_bytes())
            cert_serial = format(cert.serial_number, "X")
            ok(f"证书序列号（来自 apiclient_cert.pem）= {mask(cert_serial, 8)}")
            if settings.WX_SERIAL_NO and cert_serial.upper() != settings.WX_SERIAL_NO.strip().upper():
                err("证书序列号与 WX_SERIAL_NO 不一致", "请求头 serial_no 必须与签名私钥对应的证书一致，否则报「商户证书序列号有误」")
            cn = ""
            for attr in cert.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME):
                cn = str(attr.value)
            if cn.isdigit():
                ok(f"证书 CN 里的商户号 = {cn}")
                if settings.WX_MCHID and cn != settings.WX_MCHID:
                    err(f"商户号不匹配：证书 CN={cn}，WX_MCHID={settings.WX_MCHID}")
        except Exception as exc:  # noqa: BLE001
            warn(f"读取 apiclient_cert.pem 失败：{exc}")
    else:
        warn(f"同目录没有 apiclient_cert.pem，跳过序列号/商户号交叉校验（建议放同一目录，便于核对）")

    # v3 密钥（回调解密要用）
    if not settings.WX_API_V3_KEY:
        warn("WX_API_V3_KEY 未填（32 位）。商户平台 → 账户中心 → API 安全 → 设置 APIv3 密钥；回调报文解密需要它")
    elif len(settings.WX_API_V3_KEY) != 32:
        err(f"WX_API_V3_KEY 长度 {len(settings.WX_API_V3_KEY)}，必须 32 位")
    else:
        ok("WX_API_V3_KEY 长度 32 位")

    check_url_https("WX_NOTIFY_URL", settings.WX_NOTIFY_URL, required=True)


def check_alipay() -> None:
    print("\n【支付宝 · 当面付 precreate】")
    if not settings.ALIPAY_APP_ID:
        err("ALIPAY_APP_ID 未填", "= 应用 ID。open.alipay.com → 控制台 → 我的应用 → 应用详情，应用名下方那串数字")
    elif not settings.ALIPAY_APP_ID.isdigit():
        err(f"ALIPAY_APP_ID 格式可疑：{settings.ALIPAY_APP_ID}（应为纯数字）")
    else:
        ok(f"ALIPAY_APP_ID = {mask(settings.ALIPAY_APP_ID, 4)}")

    key_str = (settings.ALIPAY_PRIVATE_KEY or "").strip().replace("\\n", "\n")
    if not key_str:
        err("ALIPAY_PRIVATE_KEY 未填", "= 应用私钥。开放平台 → 开发设置 → 接口加签方式 → 公钥模式，用「支付宝密钥工具」生成的 RSA2 应用私钥")
    else:
        try:
            if "BEGIN" not in key_str:
                body = "\n".join(key_str[i : i + 64] for i in range(0, len(key_str), 64))
                key_str = f"-----BEGIN RSA PRIVATE KEY-----\n{body}\n-----END RSA PRIVATE KEY-----"
            key = serialization.load_pem_private_key(key_str.encode(), password=None)
            ok(f"应用私钥可加载（RSA {key.key_size} 位）")
            if key.key_size != 2048:
                warn(f"私钥 {key.key_size} 位，RSA2 通常用 2048 位")
        except Exception as exc:  # noqa: BLE001
            err(f"应用私钥无法解析：{exc}", "确认是密钥工具生成的 RSA2 私钥（PKCS8 或 PKCS1 均可），且没有多余空格/换行")

    if not settings.ALIPAY_PUBLIC_KEY:
        warn("ALIPAY_PUBLIC_KEY 未填（验签用它，回调入账时校验签名；强烈建议补上）")
    else:
        ok("ALIPAY_PUBLIC_KEY 已填")

    ok(f"ALIPAY_GATEWAY = {settings.ALIPAY_GATEWAY}")
    check_url_https("ALIPAY_NOTIFY_URL", settings.ALIPAY_NOTIFY_URL, required=False)


def main() -> int:
    print("=" * 66)
    print(" 支付商户参数体检（只读校验，不发起任何真实下单）")
    print("=" * 66)

    provider = (settings.PAY_PROVIDER or "mock").strip().lower()
    print(f"\n当前 PAY_PROVIDER = {provider}")
    print(f"PAY_MOCK_ENABLED = {settings.PAY_MOCK_ENABLED}   is_production = {settings.is_production}")
    print(f".env 路径推测 = {Path.cwd() / '.env'}  存在={((Path.cwd() / '.env').exists())}")

    if provider == "mock":
        print("\n[提示] 当前是 mock 沙箱通道，真实收款参数即使填了也不会被使用。")
        print("       要切真实收款：PAY_PROVIDER=wxpay（或 alipay）+ PAY_MOCK_ENABLED=false")
        if settings.PAY_MOCK_ENABLED and settings.is_production:
            err("生产环境仍开着 PAY_MOCK_ENABLED=true", "生产必须关闭，否则接口会拒绝创建 mock 单")
        print("\n以下为「切到真实通道后需要补齐的项」预检：")

    if provider in ("mock", "wxpay"):
        check_wxpay()
    if provider in ("mock", "alipay"):
        check_alipay()

    print("\n" + "=" * 66)
    if problems:
        print(f" 共 {len(problems)} 项待处理：")
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}")
        print("\n 填完 .env 后重跑本脚本，全绿再改 PAY_PROVIDER 切真实通道。")
        return 1
    print(" 全部通过。可以改 PAY_PROVIDER 并重启后端验证。")
    print(" 本地自测建议：先用 0.01 元真实下单，确认返回 code_url / qr_code 后再放量。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
