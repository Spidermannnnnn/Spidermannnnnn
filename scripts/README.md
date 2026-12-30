# 本地服务启动

当前单机内测栈通过 NSSM 注册为 Windows 服务，启动依赖顺序为：

`postgresql-x64-16 (5434)` → `Memurai Redis (6379)` → `AIDramaMinio (9005/9006)` → `AIDramaApi (8100)` → `AIDramaApi8101 (8101)` → `AIDramaCelery` → `AIDramaMediaMtx (1935/8888/8889/9997)` → `AIDramaWebProxy (8080)`。

以下脚本都需要在**管理员 PowerShell** 中运行；脚本会把启动过程落盘到 `E:\Project\ai_drama_saas\logs\`。

## 一键启动已停止的服务

不停止、不重启正在运行的服务，只拉起缺失/已停止的服务并做端口与 HTTP 探针：

```powershell
powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\start_all_services.ps1
```

也可以双击 `scripts\start_all_services.cmd`。

## 全量停止后重启

适合代码或配置改动后需要完整冷重启的场景：

```powershell
powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\restart_all_services.ps1
```

## 仅重启 API 与 Celery

只重启 8100、8101 和 Celery worker，不重启数据库、Redis、MinIO、MediaMTX 与 Nginx；适合后端代码热加载：

```powershell
powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\restart_api_services.ps1
```

## 运行态自检

```powershell
powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\check_stack.ps1
```

验收地址：前端 `http://127.0.0.1:8080`；API 文档 `http://127.0.0.1:8100/docs`、`http://127.0.0.1:8101/docs`；MinIO 控制台 `http://127.0.0.1:9006`；MediaMTX API `http://127.0.0.1:9997/v3/paths/list`。

## 历史 Docker Compose 入口

`scripts\start-all.bat` 是早期 Docker Compose 路径；当前本机 NSSM 服务栈不依赖该脚本。

## 云服务器部署

阿里云 ECS 或腾讯云 CVM 可使用项目根目录的 `scripts/deploy-cloud.sh`。
脚本要求 Linux 服务器已安装 Docker Engine 和 Compose plugin，并已按根目录
`DEPLOY.md` 配置 `.env`、域名解析和安全组。它会校验配置并构建启动 Compose
服务；不会替你创建云资源、配置安全组或安装 Docker。
