"""prod_shot model_id 模型池字段

Revision ID: a1b2c3d4e5f6
Revises: c8f2a4d61907
Create Date: 2026-12-16 23:55:00.000000

P0-1 模型池：分镜可绑定模型注册表（model_registry）内的具体模型 ID，
未指定时按 provider/auto 解析通道。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'c8f2a4d61907'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('prod_shot', sa.Column('model_id', sa.String(length=64), nullable=True))
    op.create_index('ix_prod_shot_model_id', 'prod_shot', ['model_id'], if_not_exists=True)


def downgrade() -> None:
    op.drop_index('ix_prod_shot_model_id', table_name='prod_shot')
    op.drop_column('prod_shot', 'model_id')
