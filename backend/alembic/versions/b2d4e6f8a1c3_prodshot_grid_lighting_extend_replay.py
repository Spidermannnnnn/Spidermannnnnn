"""prod_shot shot_grid lighting extend replay_url

Revision ID: b2d4e6f8a1c3
Revises: a7c2d9e1f3b4
Create Date: 2026-12-15 21:50:00.000000

分镜增强：宫格分镜方案 shot_grid、灯光预设 lighting、画面推演 extend、
复刻来源视频 replay_url。模型生成调用先留钩子，字段空值由应用层兜底。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2d4e6f8a1c3'
down_revision: Union[str, Sequence[str], None] = 'a7c2d9e1f3b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('prod_shot', sa.Column('shot_grid', sa.JSON(), nullable=True))
    op.add_column('prod_shot', sa.Column('lighting', sa.JSON(), nullable=True))
    op.add_column('prod_shot', sa.Column('extend', sa.JSON(), nullable=True))
    op.add_column('prod_shot', sa.Column('replay_url', sa.String(length=1024), nullable=True))


def downgrade() -> None:
    op.drop_column('prod_shot', 'replay_url')
    op.drop_column('prod_shot', 'extend')
    op.drop_column('prod_shot', 'lighting')
    op.drop_column('prod_shot', 'shot_grid')
