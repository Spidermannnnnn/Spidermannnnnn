"""pricing_config.model_rates 模型梯度单价

Revision ID: h8c9d0e1f2a3
Revises: g7b8c9d0e1f2
Create Date: 2026-12-17 04:00:00.000000

P4-3：按模型/档位配置梯度单价；缺省回退基础单价。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'h8c9d0e1f2a3'
down_revision: Union[str, Sequence[str], None] = 'g7b8c9d0e1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'pricing_config',
        sa.Column('model_rates', sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('pricing_config', 'model_rates')
