"""workflow_template.cross_drama 跨剧目复用开关

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-17 02:00:00.000000

P2-2：模板是否允许复用到其他剧目；False 时仅在所属剧目内实例化/批量。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f6a7b8c9d0e1'
down_revision: Union[str, Sequence[str], None] = 'e5f6a7b8c9d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'workflow_template',
        sa.Column('cross_drama', sa.Boolean(), default=True),
    )


def downgrade() -> None:
    op.drop_column('workflow_template', 'cross_drama')
