"""wallet hardening: flags + allow_direct switch + snapshot trigger + record immutable

固化原手动 psql 改动(无版本控制), 使其可复现/可回滚:
  1. wallet_flags 表 + wallet_allow_direct() 开关函数(SECURITY DEFINER, 表驱动)
  2. wallet_forbid_direct_update() 触发器: 拦 wallet.balance 直改(快照)
  3. wallet_record 流水表权限收紧: 应用角色只 INSERT/SELECT, 不可改/删/清

⚠️ 幂等: 可重复执行; 已在库手动做过时用 `alembic stamp j1b2c3d4e5f6` 标记
⚠️ 应用角色名默认 drama_app, 按环境调整 APP_ROLE

Revision ID: j1b2c3d4e5f6
Revises: i0a1b2c3d4e5
"""
from alembic import op

revision = "j1b2c3d4e5f6"
down_revision = "i0a1b2c3d4e5"
branch_labels = None
depends_on = None

APP_ROLE = "drama_app"


def upgrade() -> None:
    # 1. wallet_flags 表 + 开关函数
    op.execute("""
        CREATE TABLE IF NOT EXISTS wallet_flags (
            k text PRIMARY KEY,
            v boolean NOT NULL DEFAULT false
        );
    """)
    op.execute("""
        INSERT INTO wallet_flags (k, v) VALUES ('allow_direct', false)
        ON CONFLICT (k) DO NOTHING;
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION public.wallet_allow_direct(p boolean)
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path TO 'public'
        AS $function$
            UPDATE wallet_flags SET v = p WHERE k = 'allow_direct';
        $function$;
    """)

    # 2. 快照直改防护触发器
    op.execute("""
        CREATE OR REPLACE FUNCTION public.wallet_forbid_direct_update()
        RETURNS trigger LANGUAGE plpgsql AS $function$
        DECLARE allowed boolean;
        BEGIN
            IF TG_OP <> 'UPDATE' THEN RETURN NEW; END IF;
            SELECT v INTO allowed FROM wallet_flags WHERE k = 'allow_direct';
            IF COALESCE(allowed, false) THEN
                INSERT INTO tg_probe(who)
                VALUES (current_user || '|direct-allowed|wallet=' || OLD.id
                        || '|' || OLD.balance || '->' || NEW.balance);
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'wallet.balance direct update forbidden (wallet_id=%)', OLD.id;
        END;
        $function$;
    """)
    op.execute("""
        DROP TRIGGER IF EXISTS trg_wallet_forbid_direct_update ON wallet;
        CREATE TRIGGER trg_wallet_forbid_direct_update
            BEFORE UPDATE ON wallet
            FOR EACH ROW EXECUTE FUNCTION public.wallet_forbid_direct_update();
    """)

    # 3. 流水表权限收紧
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON wallet_record FROM {APP_ROLE};")
    op.execute(f"GRANT SELECT, INSERT ON wallet_record TO {APP_ROLE};")


def downgrade() -> None:
    op.execute(f"GRANT UPDATE, DELETE, TRUNCATE ON wallet_record TO {APP_ROLE};")
    op.execute("DROP TRIGGER IF EXISTS trg_wallet_forbid_direct_update ON wallet;")
    op.execute("DROP FUNCTION IF EXISTS public.wallet_forbid_direct_update();")
    op.execute("DROP FUNCTION IF EXISTS public.wallet_allow_direct(boolean);")
    op.execute("DROP TABLE IF EXISTS wallet_flags;")