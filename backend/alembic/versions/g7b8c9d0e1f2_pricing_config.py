"""pricing_config 定价配置表（模型单价后台可配）

Revision ID: g7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-17 03:00:00.000000

P3-1：租户级/全局出片单价覆盖；缺省回退 settings。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'g7b8c9d0e1f2'
down_revision: Union[str, Sequence[str], None] = 'f6a7b8c9d0e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'pricing_config',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False, index=True),
        sa.Column('draft_per_min', sa.Float(), nullable=True),
        sa.Column('final_per_min', sa.Float(), nullable=True),
        sa.Column('cloud_price_per_sec', sa.Float(), nullable=True),
        sa.Column('cloud_cost_per_sec', sa.Float(), nullable=True),
        sa.Column('cloud_min_purchase_sec', sa.Integer(), nullable=True),
        sa.Column('note', sa.String(length=200), nullable=True),
        sa.Column('updated_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.UniqueConstraint('tenant_id', name='uq_pricing_tenant'),
    )


def downgrade() -> None:
    op.drop_table('pricing_config')
