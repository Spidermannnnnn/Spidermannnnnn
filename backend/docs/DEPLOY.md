# 数据库部署事实（勿删 · 勿初始化）

## 程序与数据分离
- 程序目录：C:\Program Files\PostgreSQL\16\bin\
- **数据目录：D:\Dowload\postgresql\data  ← 活库 PGDATA，严禁删除 / 严禁 initdb**
- 服务名：postgresql-x64-16
- 端口：**5434**（非默认 5432）
- 库 / 账号：dh_saas / drama_app（普通账号，无 pg_read_all_settings）
- 迁移账号：postgres（本机 trust 空密码，表 owner）

## 判活库的唯一可靠方法
看服务的 -D 启动参数，别看进程路径、别看目录长相：
  Get-CimInstance Win32_Service | ? { $_.PathName -like '*postgres*' } | % { $_.PathName }

## 数据表事实（写 SQL 前对照，别猜列名/表名）
- 单数：wallet、wallet_record、user_subscription、tenant_subscriptions
- 复数：users、user_roles、roles、tenants
- 没有 user_role（是 user_roles）、没有 wallets（是 wallet）
- wallet_record 只增不删，是查余额/对账的第一证据

## 已清理
- D:\Dowload\postgresql\pssql（遗留配置目录，无服务/进程引用），2026-12-20 删除

## 闲置
- 服务 postgresql-x64-17 [Stopped]，可禁用
