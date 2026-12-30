# 缺失值与阻塞项盘点

> 由 `backend/scripts/audit_missing_values.py` 生成，重跑即可刷新。

> 拿到值后用 `backend/scripts/fill_keys.py` 一次写入并验活：
>
> `python scripts/fill_keys.py --volc-ark-key=xxx --volc-ark-vision-model=ep-xxx --verify --restart`

## 一、配置缺失（按功能归组）

| 功能 | 缺失项 | 现状 | 去哪拿 |
| --- | --- | --- | --- |
| 画面级模型审核（智谱/火山，二选一即可） | `VOLC_ARK_KEY` | 空 | 火山方舟控制台 → API Key 管理 → 新建（volcengine.com/product/ark），需同时配 VOLC_ARK_VISION_MODEL 接入点 |
| 云端视频出片（ApiProvider） | `VIDEO_API_BASE`, `VIDEO_API_KEY` | 空 | 方舟异步任务链路（提交→轮询→下载）已落地；base 留空复用 `VOLC_ARK_BASE`，key 留空复用 `VOLC_ARK_KEY`，故通常只需在方舟控制台配一个 API Key（volcengine.com/product/ark） |
| 剧本生成 | `DEEPSEEK_API_KEY` | 空 | platform.deepseek.com → API Keys（base/model 已有默认值） |
| 通用 LLM 辅助 | `LLM_API_KEY`, `LLM_API_URL` | 空 | 任意 OpenAI 兼容服务的 Key；LLM_API_URL 填 chat/completions 全地址；— |
| 火山 TTS 音色 | `VOLC_ACCESS_KEY`, `VOLC_SECRET_KEY`, `VOLC_APPID` | 空 | 火山控制台 → 访问控制 IAM → 密钥管理（语音合成用 AK/SK）；同上；语音技术控制台 → 应用管理 → AppID |
| 微信支付 | `WX_APPID`, `WX_MCHID`, `WX_SERIAL_NO`, `WX_PRIVATE_KEY_PATH`, `WX_API_V3_KEY`, `WX_PLATFORM_CERT_PATH`, `WX_NOTIFY_URL` | 空 | 微信支付商户平台 → 产品中心 → AppID 账号；商户平台首页商户号；商户平台 → API 安全 → 证书序列号；商户平台下载的 apiclient_key.pem 落盘路径；商户平台 → API 安全 → APIv3 密钥；商户平台下载的平台证书 wechatpay_*.pem 路径；公网可访问的回调地址，如 https://your.domain/api/v1/pay/wx/notify |
| 支付宝支付 | `ALIPAY_APP_ID`, `ALIPAY_PRIVATE_KEY`, `ALIPAY_PUBLIC_KEY`, `ALIPAY_NOTIFY_URL` | 空 | 支付宝开放平台 → 应用详情 → APPID；开放平台 → 密钥工具生成的应用私钥；开放平台 → 支付宝公钥；公网回调地址 |
| CDN 播放加速 | `CDN_BASE_URL`, `PUBLIC_DOMAIN` | 空 | CDN 控制台 → 域名管理，形如 https://cdn.your.domain；对外访问域名（播放地址签发用） |

## 二、业务数据缺失

| 数据 | 现状 | 影响 |
| --- | --- | --- |
| 剧目备案号 | 2/3 条为空 | 预审记 warn `no_filing_no`，上架前必须补齐 |
| 创作资产（角色/场景/道具/服装） | 22 条 | 分镜无法引用角色 → 本地数字人没有参考图就出不了片 |
| 分镜 | 0 条 | 时间轴无素材可导出 |
| 时间轴 | 1 条 | 尚未配置转场/字幕/配乐 |
| 配乐库 `bgm` | 0 条 | 时间轴配乐轨只能手填外链，站内无曲库可选 |

补数据：资产/分镜走 `POST /api/v1/production/assets|shots`，配乐走素材上传后填 `bgm.url`，备案号在剧目编辑里补。

## 三、其余空值（不阻塞当前链路）

`MODERATION_API_BASE`、`MODERATION_API_KEY`、`VOLC_ARK_VISION_MODEL`

汇总：**8 项功能被配置卡住**，**3 个非阻塞空值**（多为可选增强项）。
