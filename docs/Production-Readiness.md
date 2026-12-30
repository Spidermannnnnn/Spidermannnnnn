# 生产化就绪清单（Production Readiness）

最后更新：2026-11-26（本轮实测刷新）

结论先行：**当前是"可内测的单机环境"，不是生产级应用。**
功能与业务逻辑约 **85%**，生产化运维约 **30%**，合规约 **25%**。
每项都写了验收命令/实测数字，做到哪一项就把状态改成 done，不靠感觉。

---

## 0. 本轮实测快照（2026-11-26）

**运行态**：10 个端口全部 LISTEN；探针 `8100/healthz`、`8100/healthz/capacity`、`8101/healthz`、`8080/`、`8080/healthz`、`9005/minio/health/live`、`9997/v3/paths/list` 全部 200。

**容量**：DB worst-case 80 ≤ 预算 90，`db_budget.ok=true`；Redis 连接 12 / 单进程上限 50。

**Provider 健康**：

| Provider | 状态 | 原因 |
|---|---|---|
| mock | available | ok |
| local（MuseTalk） | available | ok，单镜头真实出片已验收 |
| api（云端出片） | unavailable | 未配置 `VIDEO_API_BASE / VIDEO_API_KEY` |

**审核**：`moderation.configured=true`，provider=zhipu，模型 `glm-4.1v-thinking-flash`。

**业务数据（public 53 表）**：

| 表 | 行数 | 表 | 行数 |
|---|---|---|---|
| users | 2 | prod_asset | 22 |
| drama | 3 | prod_shot | 0 |
| prod_review | 45 | prod_timeline | 1 |
| bgm | 0 | recharge_orders | 14 |
| billing_record | 286 | wallet_record | 71 |
| bill_records | 24 | redeem_code | 2 |
| user_subscription | 1 | tenants | 1 |
| drama_render_task | 9 | wallet | 2 |

剧目合规字段：

| id | 标题 | 状态 | 备案号 | 成片 | 素材授权 |
|---|---|---|---|---|---|
| 1 | 龙王归来：赘婿逆袭 | published | Y | Y | Y |
| 2 | 总裁的替身新娘 | published | N | Y | N |
| 3 | 夜色沉沦 | published | N | Y | N |

**未启动的外部服务**：ComfyUI `8188`、Comfy 网关 `8081`、LivePortrait `9870`、Vite `5173` 全部 CLOSED。

---

## 1. 已达标（有实测证据）

| 项 | 证据 |
|---|---|
| 业务主链路闭环（剧目→资产→分镜→渲染→审核→导出） | 两段式计费幂等、SSE 跨进程推送、9 个补挂 router、审核 fail-closed 等回归全绿（见 Remaining-Modules / Render-Chain 文档） |
| 本地数字人单镜头出片 | MuseTalk Provider 真跑：1330×1772 H.264+AAC，嘴部开合抽帧可见，`status=success` |
| 容量与过载保护 | `/healthz/capacity` worst=80 ≤ 预算 90 < 100；过载返回 503 + `Retry-After` |
| 审核闸门 fail-closed | `MODERATION_FAIL_CLOSED=True`；三类 gap 升 major 并阻塞，三态人工复核 |
| 注册/登录模块 | 账号密码注册 + 登录 + `/me` 闭环；用户名小写归一化、保留字拦截；验证码链路可配置（默认关闭） |
| 开机自启不依赖登录 | PG / Memurai / MinIO / 4 个应用 / MediaMTX / Nginx 均为 Windows 服务，进程在 Session 0；`check_stack.ps1` 自检 |
| 反向代理 + 静态托管 | nginx 直出 `frontend\dist`，`/api`、`/ws`、`/sse`、`/task/stream`、`/storage` 实测通过 |
| 一键自检与启停 | `scripts\check_stack.ps1`、`start_all_services.ps1`、`restart_all_services.ps1` |

---

## 2. P0 阻断项（不做完不能对外）

| # | 项 | 现状（实测） | 目标 | 验收 |
|---|---|---|---|---|
| 1 | 真支付 | `PAY_PROVIDER=mock`、`PAY_MOCK_ENABLED=true`；微信 7 字段、支付宝 4 字段全空；无支付二维码与回调对账闭环 | 接真渠道并对账；做不到就**关闭收费入口**做免费内测 | 下单→支付回调→余额/订单状态闭环，能对账；`PAY_MOCK_ENABLED=false` |
| 2 | 域名 + HTTPS + 公网入口 | 仅本机 `127.0.0.1:8080` HTTP；80/443 空；`PUBLIC_DOMAIN`、`CDN_BASE_URL` 空 | 域名 + 证书 + 443（模板见 §4） | `curl -I https://域名/` 200 且证书链有效 |
| 3 | 合规上线物料 | ICP/公安备案号「待填写」；协议主体名称/联系方式为占位 `____`；2/3 剧目缺备案号、缺素材授权；生成式 AI 备案/算法备案未办 | 备案号、运营主体、客服联系方式、用户协议/隐私政策/未成年人保护/举报投诉物料齐备；缺项剧目补齐或下架 | 上线物料齐备；合规看板 `complete` 覆盖全部在售剧目 |
| 4 | 生产安全基线 | `SECRET_KEY` 仍是 dev 值；DB `postgres/root`；MinIO 桶匿名只读；应用服务跑 LocalSystem；`ENV=development`、`DEBUG=true` | 替换强随机 SECRET_KEY；改 DB/MinIO 强口令；最小权限服务账号；生产关闭 DEBUG、关文档；收敛匿名读 | `assert_production_ready()` 通过；无 dev 默认值残留 |
| 5 | 外部能力凭证 | `VIDEO_API_BASE/KEY`、`DEEPSEEK_API_KEY`、`LLM_API_KEY/URL`、火山 `VOLC_ACCESS_KEY/SECRET_KEY/APPID` 全空；云端出片/剧本生成/通用 LLM/火山 TTS 不可用（local 数字人、edge-tts 可兜底） | 按业务需要回填对应凭证并验活 | 对应 Provider `configured/available=true`，真实任务跑通 |

---

## 3. P1 / P2（上线后 1~2 周内必须补）

### P1（可观测、数据安全与业务数据）

- **备份**：PG 每日 `pg_dump` 保留 7 天；MinIO 桶目录快照或异地同步。验收：能从备份恢复到空库并跑通登录。当前**无备份脚本/计划任务**。
- **监控告警**：`/healthz`、`/healthz/capacity`、磁盘、服务存活；异常主动通知。验收：人为停一个服务，5 分钟内收到告警。当前**只有手动自检，无主动告警**。
- **日志聚合**：`logs\services\*.log` + nginx access/error 统一收集，按 trace id 串起一次请求。当前**分散落盘，无聚合**。
- **业务数据补齐**：分镜 `prod_shot=0`、BGM `bgm=0`、时间轴仅 1 条且未配转场/字幕/配乐；剧目 #2/#3 补备案号与素材授权。
- **限流叠加**：nginx 层 `limit_req` 与后端限流叠加，防单 IP 打穿。
- **服务账号隔离**：4 个应用服务现在跑 LocalSystem，应改专用本地账号（最小权限）。

### P2（架构与未接通模块）

- **多实例**：`AIDramaApi8101` 已存在，可扩到 nginx upstream 多节点；Celery 单副本保持。
- **CI/CD 与回滚**：构建、迁移、灰度、回滚版本化；当前无流水线。
- **压测复验**：按真实登录态重跑容量基线。
- **未接通的业务模块**：直播/弹幕/礼物/头像 RTC 相关表数据为 0；LivePortrait `9870`、ComfyUI `8188/8081` 未启动；`avatar_rtc` 依赖外部服务。
- **观众端**：uniapp 仍是 HBuilderX 工程，未接 WS 弹幕 / SSE。
- **Docker/WSL 僵尸清理**：历史 CrashLoop 容器与 WSL 挂起资源待清理。
- **已知技术债**：`bill_records` 历史口径未回填；套餐购买未校验 `sub_account_max`；CDN 签名域名是占位；前端三份死代码未删；`avatar_rtc` 外部依赖；部分残留脚本/死代码待清。

---

## 4. HTTPS 模板（有域名后替换 listen 8080 段）

nginx.conf 里加一个 server 块，`AIDramaWebProxy` 不用改注册方式：

```
    server {
        listen       443 ssl http2;
        server_name  your.domain.com;

        ssl_certificate      E:/Project/ai_drama_saas/certs/fullchain.pem;
        ssl_certificate_key  E:/Project/ai_drama_saas/certs/privkey.pem;
        ssl_protocols        TLSv1.2 TLSv1.3;
        ssl_session_cache    shared:SSL:10m;
        ssl_session_timeout 10m;
        add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

        # 其余 location 与 8080 的 server 块完全一致，直接复制
    }

    # 80 只做 301 跳转
    server {
        listen 80;
        server_name your.domain.com;
        return 301 https://$host$request_uri;
    }
```

内测阶段若无域名，可先用自签证书在本机验证链路（浏览器会报不受信，属预期）：

```
openssl req -x509 -newkey rsa:2048 -nodes -keyout certs/privkey.pem -out certs/fullchain.pem ^
  -days 365 -subj "/CN=127.0.0.1" -addext "subjectAltName=IP:127.0.0.1"
```

---

## 5. 上线前 30 分钟检查序列

```powershell
powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\check_stack.ps1 -ExpectBoot
curl -s -o nul -w "%%{http_code}" http://127.0.0.1:8080/            # 期望 200
curl -s -o nul -w "%%{http_code}" http://127.0.0.1:8080/healthz     # 期望 200
curl -s -o nul -w "%%{http_code}" http://127.0.0.1:8080/api/v1/production/providers  # 期望 200/401
```

全部满足后，再做一次真冷重启（不登录）+ 上述自检，确认 `boot task fired after startup`、`minio owned by service session`、`service AIDramaWebProxy Running` 三条同时成立。

---

## 6. 配置缺失速查

最新机器盘点见 `docs/Missing-Values.md`（由 `backend/scripts/audit_missing_values.py` 生成，重跑刷新）。
本轮：**8 项功能被配置卡住**，3 个非阻塞空值；审核 Key 已就位（智谱），火山备选 Key 仍空。
