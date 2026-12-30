"""webhook_subscription / webhook_delivery 表

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-17 01:00:00.000000

P1-2：第三方事件回调订阅与投递记录（HMAC-SHA256 签名 + 失败重试）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e5f6a7b8c9d0'
down_revision: Union[str, Sequence[str], None] = 'd4e5f6a7b8c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'webhook_subscription',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), nullable=True, index=True),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('url', sa.String(length=1024), nullable=False),
        sa.Column('events', sa.JSON(), default=list),
        sa.Column('secret', sa.String(length=128), nullable=False),
        sa.Column('headers', sa.JSON(), default=dict),
        sa.Column('status', sa.String(length=16), default='active', index=True),
        sa.Column('fail_count', sa.Integer(), default=0),
        sa.Column('last_triggered_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
    )
    op.create_table(
        'webhook_delivery',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('subscription_id', sa.Integer(), nullable=False, index=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False, index=True),
        sa.Column('event_type', sa.String(length=40), nullable=False, index=True),
        sa.Column('payload', sa.JSON(), default=dict),
        sa.Column('status', sa.String(length=16), default='pending', index=True),
        sa.Column('attempts', sa.Integer(), default=0),
        sa.Column('response_code', sa.Integer(), nullable=True),
        sa.Column('error', sa.Text(), default=''),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('delivered_at', sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('webhook_delivery')
    op.drop_table('webhook_subscription')
