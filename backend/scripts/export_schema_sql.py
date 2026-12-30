"""
导出完整建库 SQL（docs/schema.sql）

内容 = 头部说明 + 47→N 张表的 CREATE TABLE/INDEX + 基础种子数据。
模型改动后重跑本脚本即可，不要手工改 schema.sql。

用法：
    cd E:\\Project\\ai_drama_saas\\backend
    & "..\\.venv\\Scripts\\python.exe" scripts\\export_schema_sql.py
"""
import importlib
import os
import pkgutil
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)
os.chdir(BACKEND_DIR)

from sqlalchemy.dialects import postgresql  # noqa: E402
from sqlalchemy.schema import CreateTable, CreateIndex  # noqa: E402

from src.db.database import Base  # noqa: E402
import src.models as models_pkg  # noqa: E402

OUT = os.path.join(ROOT_DIR, "docs", "schema.sql")

SEEDS = """
-- ============================================================
-- 第 2 节：基础种子数据
-- ============================================================

-- 系统默认租户（user.tenant_id 默认取 0，充值/解锁记录外键依赖这条）
INSERT INTO tenants (id, name, contact_email, is_active, created_at)
VALUES (0, '系统默认租户', 'admin@local', true, now())
ON CONFLICT (id) DO NOTHING;

-- 全局角色（require_permission 依赖 roles.permissions，含 "*" 即全权限）
INSERT INTO roles (id, name, tenant_id, is_global, permissions) VALUES
  (1, '全局管理员', NULL, true, '["*"]'::json),
  (2, '普通用户',   NULL, true, '[]'::json)
ON CONFLICT (id) DO NOTHING;

-- 套餐
INSERT INTO plans (id, name, price_month, price_year, render_minutes, storage_gb, ai_count, sub_account_max, is_free, is_active, created_at) VALUES
  (1, '免费体验版',     0,    0,    10,   5,   200,   1,   true,  true, now()),
  (2, '基础创作者版',  99,  950,    60,  30,  2000,   5,   false, true, now()),
  (3, '专业工作室版', 299, 2870,   300, 100, 10000,  20,   false, true, now()),
  (4, '企业版',       899, 8630,  1200, 500, 50000, 999,   false, true, now())
ON CONFLICT (id) DO NOTHING;

-- 演示短剧（观众端列表用；正式环境请通过后台替换封面与成片地址）
-- 合规列显式赋值：ai_generated 为 NOT NULL，种子不写会撞约束
INSERT INTO drama (id, title, cover, description, price, final_video_url, free_preview_sec, status, sort, tenant_id,
                   ai_generated, ai_label_text, filing_no, asset_license, created_at) VALUES
  (1, '龙王归来：赘婿逆袭', 'https://picsum.photos/seed/dramacover/480/640', '都市爽剧 · 赘婿逆袭，一夜翻身', 0.0,
   'https://media.w3.org/2010/05/sintel/trailer.mp4', 60, 'published', 10, 0,
   true, '本剧由AI生成', '网剧审字（2026）第001号', '人脸与配乐授权见授权书附件', now()),
  (2, '总裁的替身新娘', 'https://picsum.photos/seed/dramacover/480/640', '虐恋甜宠 · 替身新娘的反击', 9.9,
   'https://media.w3.org/2010/05/sintel/trailer.mp4', 90, 'published', 8, 0,
   true, '本剧由AI生成', NULL, NULL, now()),
  (3, '夜色沉沦', 'https://picsum.photos/seed/dramacover/480/640', '悬疑情感 · 一桩旧案牵出十年秘密', 19.9,
   'https://media.w3.org/2010/05/sintel/trailer.mp4', 60, 'published', 6, 0,
   true, '本剧由AI生成', NULL, NULL, now())
ON CONFLICT (id) DO NOTHING;

-- 管理员账号由 scripts/_legacy_oneoff/create_admin.py 或注册接口创建，
-- 创建后绑定全局管理员角色：
-- INSERT INTO user_roles (user_id, role_id) VALUES (<admin_user_id>, 1);

-- ============================================================
-- 第 3 节：把自增序列对齐到已插入的显式 id
-- 上面种子用固定 id 插入，不会推进 id 序列；不对齐的话，
-- 后续 INSERT（如后台新建剧目）会撞 drama_pkey 唯一约束。
-- ============================================================
SELECT setval(pg_get_serial_sequence('tenants', 'id'),        GREATEST((SELECT COALESCE(MAX(id),1) FROM tenants), 1), true);
SELECT setval(pg_get_serial_sequence('roles', 'id'),          GREATEST((SELECT COALESCE(MAX(id),1) FROM roles), 1), true);
SELECT setval(pg_get_serial_sequence('plans', 'id'),          GREATEST((SELECT COALESCE(MAX(id),1) FROM plans), 1), true);
SELECT setval(pg_get_serial_sequence('drama', 'id'),          GREATEST((SELECT COALESCE(MAX(id),1) FROM drama), 1), true);
"""

HEADER_TMPL = """-- ============================================================
-- AI短剧 SaaS · PostgreSQL 建库脚本
-- 本文件由 backend/scripts/export_schema_sql.py 自动生成，请勿手改
-- 目标库：dh_saas  (127.0.0.1:5434 / postgres / root)
-- 表数量：{n_tables} 张  |  语句数：{n_stmts}
--
-- 用法：
--   1) SQL 客户端（pgAdmin / Navicat / DBeaver）整文件执行
--   2) psql -h 127.0.0.1 -p 5434 -U postgres -d dh_saas -f docs\\schema.sql
--   3) python：backend/scripts/init_db_from_sql.py（会自动建库并校验）
--
-- 说明：全部为 CREATE TABLE / CREATE INDEX；重复执行会因表已存在报错，
--       需要重建请先 DROP DATABASE 或删表。
-- ============================================================

-- 第 0 节：建库（库已存在则跳过）
-- CREATE DATABASE dh_saas WITH ENCODING 'UTF8' TEMPLATE template0;

-- ============================================================
-- 第 1 节：建表 + 索引
-- ============================================================

"""


def main():
    for m in pkgutil.iter_modules(models_pkg.__path__):
        try:
            importlib.import_module(f"src.models.{m.name}")
        except Exception as e:  # noqa: BLE001
            print(f"!! 模型 {m.name} 导入失败: {type(e).__name__}: {str(e).splitlines()[0][:120]}")

    dialect = postgresql.dialect()
    stmts = []
    for t in Base.metadata.sorted_tables:
        stmts.append(str(CreateTable(t).compile(dialect=dialect)).strip() + ";")
        for i in t.indexes:
            stmts.append(str(CreateIndex(i).compile(dialect=dialect)).strip() + ";")

    header = HEADER_TMPL.format(n_tables=len(Base.metadata.sorted_tables), n_stmts=len(stmts))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(header + "\n\n".join(stmts) + "\n" + SEEDS)
    print(f"已生成 {OUT}：{len(Base.metadata.sorted_tables)} 张表 / {len(stmts)} 条 DDL")


if __name__ == "__main__":
    main()
