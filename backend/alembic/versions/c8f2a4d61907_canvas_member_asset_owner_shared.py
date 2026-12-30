"""canvas_member 团队成员 + prod_asset 归属与共享

Revision ID: c8f2a4d61907
Revises: b2d4e6f8a1c3
Create Date: 2026-12-15 22:30:00.000000

多人协同：新建 canvas_member 表（owner/editor/viewer 授权）；
prod_asset 补 owner_id（创建人归属）与 shared（团队共享开关）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c8f2a4d61907'
down_revision: Union[str, Sequence[str], None] = 'b2d4e6f8a1c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'canvas_member',
        sa.Column('id', sa.Integer(), primary_key=True, index=True),
        sa.Column('canvas_id', sa.Integer(), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), nullable=False, index=True),
        sa.Column('role', sa.String(length=16), nullable=False, server_default='viewer'),
        sa.Column('invited_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.UniqueConstraint('canvas_id', 'user_id', name='uq_canvas_member'),
    )
    op.add_column('prod_asset', sa.Column('owner_id', sa.Integer(), nullable=True, index=True))
    op.add_column('prod_asset', sa.Column('shared', sa.Boolean(), nullable=True, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column('prod_asset', 'shared')
    op.drop_column('prod_asset', 'owner_id')
    op.drop_table('canvas_member')
