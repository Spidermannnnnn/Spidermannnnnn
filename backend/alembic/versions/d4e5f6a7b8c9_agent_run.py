"""agent_run Agent 一键编排任务表

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-17 00:30:00.000000

P1-1：剧本 → 自动拆镜 → 绑素材 → 批量出片 的编排任务链记录。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, Sequence[str], None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'agent_run',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), nullable=True, index=True),
        sa.Column('drama_id', sa.Integer(), nullable=False, index=True),
        sa.Column('script_id', sa.Integer(), nullable=True, index=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('status', sa.String(length=16), default='pending', index=True),
        sa.Column('source', sa.JSON(), default=list),
        sa.Column('config', sa.JSON(), default=dict),
        sa.Column('steps', sa.JSON(), default=list),
        sa.Column('shots', sa.JSON(), default=list),
        sa.Column('total', sa.Integer(), default=0),
        sa.Column('done', sa.Integer(), default=0),
        sa.Column('failed', sa.Integer(), default=0),
        sa.Column('error', sa.Text(), default=''),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('agent_run')
