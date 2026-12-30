#!/usr/bin/env bash
# 云端一键部署：校验配置 -> 构建并启动 full profile 全栈（含 Caddy 入口）。
# 用法（项目根目录）：
#   chmod +x scripts/deploy-cloud.sh
#   ./scripts/deploy-cloud.sh
set -Eeuo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

COMPOSE="docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full"

# 1. 环境文件
if [[ ! -f .env ]]; then
    printf 'Missing %s/.env. Copy .env.example to .env and configure cloud settings first.\n' "$project_root" >&2
    exit 1
fi

# 2. Docker 与 Compose 插件
if ! command -v docker >/dev/null 2>&1; then
    printf 'Docker is required. Install Docker Engine and the Compose plugin first.\n' >&2
    exit 1
fi
docker compose version >/dev/null

# 3. 拒绝把示例占位值带上生产
if grep -Eq 'replace-with|change-me|CHANGE-ME|your-domain\.example\.com' .env; then
    printf '\n.env 仍含示例占位值。请先替换：SECRET_KEY、DB_PASS、REDIS_PASS、\nMINIO_ROOT_PASSWORD、PUBLIC_DOMAIN、CORS_ORIGINS 等，再重新部署。\n' >&2
    exit 1
fi

# 4. 校验编排配置
$COMPOSE config --quiet

# 5. 构建并启动
$COMPOSE up -d --build --remove-orphans

# 6. 状态概览
$COMPOSE ps

cat <<'TIP'

部署完成后：
  - 查看入口日志：  docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f caddy
  - 查看后端日志：  docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f fastapi
  - 查看任务 worker： docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full logs -f worker-drama worker-default
  - 首次创建管理员（二选一）：
      1) 幂等建角色+超管+钱包（随机密码，打印到日志）：
         docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full exec fastapi python -m src.seed_admin
      2) 指定强密码创建超管（已存在则跳过）：
         ADMIN_PASSWORD='至少10位强密码' docker compose -f docker-compose.yml -f docker-compose.cloud.yml --profile full exec fastapi python -m src.init_superuser
TIP
