# 云服务器部署（阿里云 ECS / 腾讯云 CVM）

部署使用现有 Vue 前端与 FastAPI 后端。PostgreSQL、Redis、MinIO、MediaMTX、
API 和 ComfyUI 网关均留在 Docker Compose 内部网络；云服务器只对外提供
HTTP/HTTPS。Caddy 自动申请和续期 TLS 证书。

## 服务器准备

- 建议使用 Ubuntu 22.04/24.04 x86_64；入门可从 4 vCPU、8 GiB 内存和 SSD
  开始评估。生成任务、并发直播和素材容量会显著影响规格，GPU 推理需另选
  GPU 实例并独立配置模型与驱动。
- 安装 Docker Engine 和 Docker Compose plugin。
- 在阿里云安全组或腾讯云防火墙中，仅开放 TCP 80/443；UDP 443 可选，用于
  HTTP/3。SSH 22 仅允许可信来源访问。
- 为域名添加 A 记录指向服务器公网 IPv4；如配置 AAAA，确保 IPv6 可达。
  域名 DNS 需能被 Caddy 的 ACME 证书服务验证。中国大陆公网服务还需按云厂商
  和所在地要求完成域名备案。
- 确保没有其他服务占用宿主机 80/443。

不要向公网开放 PostgreSQL 5432、Redis 6379、MinIO 9000/9001、API 8000、
MediaMTX 1935/8888/8889 或内部网关端口。

## 配置并部署

1. 将项目文件放到云服务器，例如 `/opt/ai_drama_saas`。不要上传个人开发机
   的 `.env`、`backend/.env` 或 `frontend/.env`；也不要上传开发产物与本地数据：
   `.venv/`、`frontend/node_modules/`、`.data/`、`logs/`、`uploads/`、
   `output_drama/`、`tmp_render/`、`.screenshots/`、各类 `*.db` / `*.bak*`。
   数据库与 MinIO 数据由服务器上的命名卷承载，不从开发机搬迁。

2. 如果服务器尚无 `.env`，复制模板；已有 `.env` 时只编辑需要的变量，不覆盖
   现有凭据：

   ```bash
   cp .env.example .env
   ```

3. 设置专用强密钥和域名。生产（`ENV=production`）启动会强制校验以下项，
   留占位值会直接启动失败：

   ```dotenv
   ENV=production
   DEBUG=false
   DOCS_ENABLED=false
   SECRET_KEY=替换为至少32位随机密钥
   HOST=https://app.example.com
   PUBLIC_DOMAIN=app.example.com
   CORS_ORIGINS=["https://app.example.com"]
   INTERNAL_TOKEN=替换为随机内部调用令牌
   CALLBACK_SECRET=替换为随机回调签名
   DB_USER=drama
   DB_PASS=替换为强数据库密码
   DB_NAME=drama_saas
   REDIS_PASS=替换为强 Redis 密码
   MINIO_ROOT_USER=替换为 MinIO 管理员用户名
   MINIO_ROOT_PASSWORD=替换为强 MinIO 密码
   ```

   可用 `openssl rand -hex 32` 生成 `SECRET_KEY`、`DB_PASS`、`REDIS_PASS`、
   `MINIO_ROOT_PASSWORD`、`INTERNAL_TOKEN`、`CALLBACK_SECRET` 的随机值。
   不要复用同一密码或提交 `.env`。模板中的支付、审核和 ngrok 配置按需填写。
4. 检查 `COMFYUI_API`：如果要使用 ComfyUI，它必须是云服务器可访问的地址；
   模板中的局域网示例地址不能直接用于云端。ComfyUI 和 GPU 模型服务不包含在
   本 Compose 部署中。
5. 在项目根目录执行：

   ```bash
   chmod +x scripts/deploy-cloud.sh
   ./scripts/deploy-cloud.sh
   ```

   脚本会先校验 `.env` 未残留示例占位值、校验 Compose 配置，再构建并启动
   **full profile** 全栈（postgres / redis / minio / fastapi / celery-worker /
   worker-drama / worker-default / frontend / caddy）。

   本工程异步任务是 **Celery 与 dramatiq 两套队列并存**，消费者缺一不可：
   - `celery-worker`：Celery，消费主渲染链路 `render_drama_flow` /
     `render_prod_shot` / `export_timeline`（对齐本机服务 `AIDramaCelery`）。
   - `worker-default`：dramatiq，消费 `default` 队列（`tts_render_task` 配音、
     `render_video_task` 等）。
   - `worker-drama`：dramatiq，消费 `drama` 队列。
   缺了任一消费者，对应任务都会堆积在 Redis 里不被执行。

   也可手动执行（注意必须带 `--profile full`，否则 pg/redis/api/web/worker 不会启动）：

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full config --quiet
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full up -d --build
   ```

6. 查看启动状态、证书申请和服务日志：

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full ps
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f caddy
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f fastapi
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f celery-worker
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f worker-drama
   docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f worker-default
   ```

   消费者正常启动判据：
   - Celery：日志出现 `celery@... ready.`，`[tasks]` 下列出 3 个主渲染任务。
   - dramatiq：日志出现 `Worker process is ready for action.`。
   若反复重启或报 `ImportError`/Redis 连接错误，先核对 `.env` 中 `REDIS_HOST`、
   `REDIS_PASS` 与 Compose 网络是否一致。

   首次证书签发需要 DNS 已生效且 80/443 可从公网到达。随后访问
   `https://app.example.com`。

## 本地 ngrok 入口（可选）

ngrok 是云服务器直连 HTTPS 的替代入口，不要求同时启用 Caddy。设置
`NGROK_AUTHTOKEN`、`NGROK_DOMAIN`，并令 `HOST` 与 `NGROK_DOMAIN` 完全相同
（均为完整 HTTPS URL），然后执行：

```bash
docker compose -f docker-compose.yml -f docker-compose.ngrok.yml --profile full up -d --build
docker compose -f docker-compose.yml -f docker-compose.ngrok.yml --profile full logs -f ngrok
```

不要同时使用 cloud 与 ngrok 两套入口，除非确实需要两个公网地址。

## 异步任务 worker：现状与上线前必检

Compose 随 full profile 启动两个 dramatiq 消费进程：

消费者与队列对应关系：
- `celery-worker`：Celery，主渲染链路（`render_drama_flow` / `render_prod_shot` / `export_timeline`）。
- `worker-default`：dramatiq，`default` 队列（`tts_render_task` 配音、`render_video_task`）。
- `worker-drama`：dramatiq，`drama` 队列。

### 已在容器栈实测通过（本机 local 栈）

- Celery worker 连上 Redis，`[tasks]` 注册 3 个主渲染任务，日志 `celery@... ready.`。
- dramatiq `worker-default` 加载 `broker / tts_asr_task / render_task`，注册
  `tts_render_task`、`render_video_task`，日志 `Worker process is ready for action.`。
- 容器内 `src.infer.edge_tts.tts_generate` 真实合成 mp3 成功（edge-tts 在线服务可达）。
- `src/dramatiq_app.py` 的 Redis 参数已由 `protocol_version=2` 改为 `protocol=2`，
  适配 redis-py 8.2.0（旧参数名会抛 `TypeError: unexpected keyword argument`）。
- `nginx/nginx.conf` 反代已修正：`/api/`、`/uploads/` 的 `proxy_pass` 去掉末尾斜杠，
  透传完整路径（FastAPI 路由前缀为 `/api/v1/...`，带尾斜杠会剥前缀导致 404）。
  经 8080 反代实测：`/api/v1/auth/login` POST 登录返回 token，`/api/v1/auth/me` 鉴权通过，
  `/storage/<bucket>/<key>` MinIO 对象 200 可下载。

### 本机两套栈并存与登录口径（2026-11-30 复核）

本机同时跑两套 ai_drama 实现，入口与数据库必须分清：

- **8080（NSSM 旧栈）**：`AIDramaWebProxy` 本机 nginx（`scripts/nginx/nginx.conf`）反代到
  `127.0.0.1:8100`，后端连本机 PG `127.0.0.1:5434/dh_saas`；`/storage/`→`127.0.0.1:9005`。
- **8088（Docker 容器栈）**：`ai_drama_web` 映射 `8088:80`，nginx 反代到容器 `fastapi:8000`，
  数据在容器 PG `dh_saas`（不映射宿主）。8080 留给旧栈正式入口，容器前端备用 8088，避免抢端口。

本次登录 401 根因：**两套库的 admin 密码都与已知值不符**（容器库与本机 5434 是独立两份数据）。
已分别重置为同一超管密码（至少 10 位）：

- 容器库：镜像内 `src/init_superuser.py` 为旧版本、无 `--force` 分支；改用容器内
  `get_password_hash` 生成 pbkdf2-sha256 hash，再 `UPDATE users` 写入。
- 本机旧库：用后端 `.venv` Python + asyncpg 连 5434，同样 `get_password_hash` 后 `UPDATE users`。

复测结论：`8080` 与 `8088` 的 `POST /api/v1/auth/login` 均返回 200（admin，is_superuser=true），
`GET /api/v1/auth/me` 带 Bearer 鉴权通过。登录限流为 Redis `auth:login:{ip}:{username}`，5 次/300 秒。

### 仍待上线前处理的遗留项

1. **端到端任务消费未在容器内验收**：当前只验证了消费者启动与 actor 注册；还需投递
   一条真实 TTS / 渲染任务，确认被对应 worker 消费、音频/成片落 MinIO、状态回写数据库，
   且不在 Redis 队列长期堆积。
2. **`src/tasks/drama/` 子包是未接线的早期骨架**：`render.py` 仍引用不存在的
   `src.core.database.AsyncSessionLocal`、`RenderTaskStatus`、`src.db.models`，
   导入即崩；`pipeline.py` 的 `start_render_pipeline` 无外部调用。主渲染走 Celery
   的 `drama_render_task`，不依赖这套骨架。上线前要么补齐该骨架导入路径，要么从
   `worker-drama` 加载清单中移除。
3. **`src/tasks/worker.py` 为死代码**：导入不存在的 `async_session`，且无路由投递
   `run_musetalk_render`；未纳入 worker 加载清单。后续清理或重写为对接
   `src.infer.musetalk` 的实现。
4. **volcengine 相关模块**：`routers/tts.py` 的火山分支为函数内延迟导入、`audit_service.py`
   顶层 `import volcengine.visual`；若镜像未打包该 SDK，审核/火山 TTS 分支不可用，
   但不影响 edge-tts 默认链路。
5. **本地兜底静态目录 `/uploads/` 直连即 404**：MinIO 可用时素材走 `/storage/`（已实测 200），
   不受影响；仅当存储兜底落本地 `uploads/` 目录时，`app.mount("/uploads", StaticFiles(directory="uploads"))`
   解析到的目录与实际落盘目录不一致，文件访问 404。上线前需核对 `UPLOAD_DIR` 绝对路径与
   StaticFiles 挂载目录一致（容器内落盘 `/app/uploads`，卷挂载为 `uploads_data:/data/uploads`）。

上线前在服务器验证：脚本生成、TTS/ASR、分镜渲染、数字人驱动、成片导出等任务投递后
确有消费者处理、状态正常写回数据库。查看消费者日志：

```bash
docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f celery-worker worker-drama worker-default
```

## 运维与边界

- Compose 会将素材 bucket 设置为匿名只读下载；不要在该 bucket 存放私密文件。
  数据库和 MinIO 数据保存在命名卷中。定期为数据库和素材做异地、加密备份，
  并实际演练恢复。
- `docker compose down` 不删除命名卷；**不要运行 `docker compose down -v`**，
  除非确认要删除数据库、Redis 和 MinIO 持久化数据。
- 发布新版本前先备份，再拉取/更新代码并执行同一组 Compose `up -d --build`。
  `fastapi` 启动时会执行 `python -m src.bootstrap` 幂等补齐缺失表结构；已有表不会被修改，
  结构变更请单独编写并执行迁移。
- 首次部署后创建管理员（二选一）：

  ```bash
  # 方式一：幂等建角色 + 超管 + 钱包，随机密码打印在日志里（重复执行不重复建号）
  docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full exec \
      fastapi python -m src.seed_admin

  # 方式二：指定至少 10 位强密码创建超管；账号已存在则跳过
  docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full exec \
      -e ADMIN_PASSWORD='替换为至少10位强密码' fastapi python -m src.init_superuser
  ```

- 支付回调默认关闭：未配置微信平台证书/APIv3 Key 或支付宝应用公钥时，回调接口返回 503，
  不会把订单置为已支付。启用步骤：
  - 微信支付 v3：把平台证书放到 `./certs/wxpay_platform.pem`，配置 `WX_APPID`、`WX_MCHID`、
    `WX_API_V3_KEY`、`WX_PLATFORM_CERT_PATH`，回调地址使用
    `https://你的域名/api/v1/pay/wxpay/callback`。
  - 支付宝：配置 `ALIPAY_APP_ID`、`ALIPAY_PUBLIC_KEY`（支付宝公钥，支持带/不带 PEM 头），
    回调地址使用 `https://你的域名/api/v1/pay/alipay/callback`。
  - 通用内部回调：`/api/v1/recharge/pay_callback` 仍需携带 `X-Callback-Token: CALLBACK_SECRET`。
- 如需使用阿里云 RDS、腾讯云数据库或云对象存储，应把服务地址、私网连通性、
  TLS 与凭据正确配置到应用环境变量，并先验证当前驱动/API 兼容性；本部署默认
  使用同一 Compose 网络中的 PostgreSQL、Redis 和 MinIO。
- 此部署只公开 Web 应用 HTTP(S)，不会开放 RTMP/WebRTC 推流或播放。公网直播
  需要独立的媒体入口、协议端口、安全组规则和带宽评估，不能仅靠 Web 隧道完成。
