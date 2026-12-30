# AI 短剧 SaaS 平台

面向短剧创作与分发的 Web SaaS：FastAPI 后端 + Vue3 管理/创作台 + uniapp 客户端。

## 技术栈

- 后端：FastAPI、SQLAlchemy、Alembic、PostgreSQL、Redis、MinIO
- 前端：Vue 3、Vite、Element Plus、Vue Flow、ECharts
- 客户端：uniapp（微信 / 抖音小程序、H5）
- 部署：Docker Compose + Caddy（自动 HTTPS）

## 快速启动（本地）

前置：Docker Desktop、Node.js 18+、Python 3.11（仅本地调试后端时需要）。

```powershell
Copy-Item .env.example .env
# 修改 .env 中的 SECRET_KEY、DB_PASS、REDIS_PASS、MINIO_ROOT_PASSWORD
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
```

- Web 控制台：http://127.0.0.1:8080
- API 文档：http://127.0.0.1:8080/docs（`DEBUG=true` 时）
- MinIO 控制台：http://127.0.0.1:19001

容器启动时会自动执行 `python -m src.bootstrap` 创建缺失的数据表；首次使用还需创建管理员账号（密码通过环境变量传入，不要写死在代码里）：

```powershell
cd backend
$env:ADMIN_PASSWORD="请替换为至少10位的强密码"
.\.venv\Scripts\python.exe -m src.init_superuser
```

## 单独启动开发服务

```powershell
# 后端（默认 8000）
cd backend
.\.venv\Scripts\python.exe -m uvicorn src.main:app --reload --port 8000

# 前端（默认 5173，已配置 /api 与 /ws 代理）
cd frontend
npm install
npm run dev
```

## 生产部署

参见 [DEPLOY.md](DEPLOY.md)。要点：

1. `.env` 中设置 `ENV=production`、`DEBUG=false`、`DOCS_ENABLED=false`，并替换全部 `replace-with-*` 占位值。
2. `CORS_ORIGINS` 必须是明确的域名列表，不能使用 `*`。
3. 生产环境启动时会自动校验：弱密钥、示例配置、CORS 通配符都会导致启动失败。
4. 数据库、Redis、MinIO 不向公网暴露端口，仅由 Caddy 对外提供 80/443。

## 上架前合规清单（中国大陆 Web/H5）

代码侧已完成：

- 登录鉴权、JWT 过期校验、登录失败限流
- 弹幕、画布、剧本文本的敏感词脱敏；弹幕黑名单与限流
- 微信支付 v3 平台证书验签 + APIv3Key 解密、支付宝 RSA2 验签，订单金额校验与幂等入账
- 通用充值回调必须携带 `CALLBACK_SECRET`，未配置支付渠道时回调返回 503
- 用户协议、隐私政策、未成年人保护、举报与投诉页面（登录页与页脚可访问）
- 生产配置强校验、CORS 收敛、安全响应头、上传目录与对象存储公开读策略

仍需业务/资质侧补齐：

- 页面中的运营主体、联系方式、ICP/公安备案号占位需替换为真实信息，并经法务审核
- 域名 ICP 备案、公安备案与网站名称一致性
- 内容审核服务（火山引擎 AK/SK）与人工复审流程、举报处理台账
- 微信支付/支付宝商户号申请、证书配置、退款与对账流程
- 算法备案（生成式 AI）、网络文化经营许可证等按业务形态确认
- 数据备份、日志留存与个人信息删除/账号注销执行流程

## 目录结构

```
backend/     FastAPI 服务、模型、路由、任务
frontend/    Vue3 管理/创作台
uniapp-client/ 小程序与 H5 客户端
nginx/       前端静态资源与 /api 反向代理
cloud/       Caddy HTTPS 入口
scripts/     启动与部署脚本
```
