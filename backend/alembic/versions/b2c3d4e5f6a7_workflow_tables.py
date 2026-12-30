"""workflow_template / workflow_batch 工作流模板与批量出片

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-16 23:58:00.000000

P0-2 模板化批量出片：
  - workflow_template：可复用节点/分镜骨架 + 全局默认参数
  - workflow_batch：一次批量出片批次（素材替换、镜头清单、进度）
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'workflow_template',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), nullable=True, index=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), default=''),
        sa.Column('category', sa.String(length=40), default=''),
        sa.Column('nodes', sa.JSON(), default=list),
        sa.Column('edges', sa.JSON(), default=list),
        sa.Column('config', sa.JSON(), default=dict),
        sa.Column('meta', sa.JSON(), default=dict),
        sa.Column('is_system', sa.Boolean(), default=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
    )
    op.create_table(
        'workflow_batch',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), nullable=True, index=True),
        sa.Column('template_id', sa.Integer(), nullable=False, index=True),
        sa.Column('drama_id', sa.Integer(), nullable=False, index=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('status', sa.String(length=16), default='pending', index=True),
        sa.Column('replacements', sa.JSON(), default=list),
        sa.Column('shots', sa.JSON(), default=list),
        sa.Column('total', sa.Integer(), default=0),
        sa.Column('done', sa.Integer(), default=0),
        sa.Column('failed', sa.Integer(), default=0),
        sa.Column('error', sa.Text(), default=''),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('workflow_batch')
    op.drop_table('workflow_template')
