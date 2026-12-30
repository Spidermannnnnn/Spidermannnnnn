"""prod_asset consistency views seed cross_drama

Revision ID: a7c2d9e1f3b4
Revises: d1cec76b1385
Create Date: 2026-12-15 21:30:00.000000

角色主体库一致性：结构化三视图 views、一致性种子 seed、跨集复用 cross_drama、
一致性元数据 consistency。老数据 ref_images 扁平列表保留不变，新列空值由应用层兜底。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c2d9e1f3b4'
down_revision: Union[str, Sequence[str], None] = 'd1cec76b1385'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('prod_asset', sa.Column('views', sa.JSON(), nullable=True))
    op.add_column('prod_asset', sa.Column('seed', sa.String(length=64), nullable=True))
    op.add_column('prod_asset', sa.Column('cross_drama', sa.Boolean(), nullable=False,
                                         server_default=sa.true()))
    op.add_column('prod_asset', sa.Column('consistency', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('prod_asset', 'consistency')
    op.drop_column('prod_asset', 'cross_drama')
    op.drop_column('prod_asset', 'seed')
    op.drop_column('prod_asset', 'views')
