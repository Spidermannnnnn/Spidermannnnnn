"""api_key 开放平台密钥表

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-17 00:05:00.000000

P0-3 开放 API：第三方 / Agent / 插件用长期 API Key 鉴权，库里只存哈希与前缀。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'api_key',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), nullable=True, index=True),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('note', sa.Text(), default=''),
        sa.Column('prefix', sa.String(length=16), nullable=False, index=True),
        sa.Column('token_hash', sa.String(length=64), nullable=False, unique=True, index=True),
        sa.Column('scopes', sa.JSON(), default=list),
        sa.Column('status', sa.String(length=16), default='active', index=True),
        sa.Column('last_used_at', sa.DateTime(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('api_key')
