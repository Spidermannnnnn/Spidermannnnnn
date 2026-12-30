"""drop personal_manual default on pay_order.channel

Revision ID: i0a1b2c3d4e5
Revises: h8c9d0e1f2a3
"""
from alembic import op

revision = "i0a1b2c3d4e5"
down_revision = "h8c9d0e1f2a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 只去默认值; 存量 personal_manual 订单保留(审计需要)
    op.execute("ALTER TABLE pay_order ALTER COLUMN channel DROP DEFAULT")


def downgrade() -> None:
    op.execute(
        "ALTER TABLE pay_order ALTER COLUMN channel SET DEFAULT 'personal_manual'"
    )
