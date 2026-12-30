# AI Drama SaaS Build & Up
Set-Location $PSScriptRoot/..

if (!(Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "⚠️  已复制 .env.example -> .env，请先编辑 .env！"
    exit
}

docker compose down
docker compose build --pull
docker compose up -d

Write-Host "✅ 服务启动完成"
Write-Host "Frontend: http://localhost"
Write-Host "API Docs: http://localhost/api/docs"
Write-Host "MinIO Console: http://localhost:9001"
