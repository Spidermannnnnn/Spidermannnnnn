"""artifact fingerprint sha256 size columns

Revision ID: d1cec76b1385
Revises: 4f305601ecff
Create Date: 2026-12-13 01:27:27.064948

产出物不可变：产物表补 sha256 + file_size（+ prod_timeline.version、
drama_render_task.output_url）。库内只存 url+sha256+size；旧版本软归档保留，不物理删除。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd1cec76b1385'
down_revision: Union[str, Sequence[str], None] = '4f305601ecff'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # prod_shot：指纹 + 体积
    op.add_column('prod_shot', sa.Column('sha256', sa.String(length=128), nullable=True))
    op.add_column('prod_shot', sa.Column('file_size', sa.BigInteger(), nullable=True))

    # prod_timeline：指纹 + 体积 + 版本号
    op.add_column('prod_timeline', sa.Column('sha256', sa.String(length=128), nullable=True))
    op.add_column('prod_timeline', sa.Column('file_size', sa.BigInteger(), nullable=True))
    op.add_column('prod_timeline', sa.Column('version', sa.Integer(), nullable=False, server_default='1'))

    # render_task：成片指纹 + 体积
    op.add_column('render_task', sa.Column('sha256', sa.String(length=128), nullable=True))
    op.add_column('render_task', sa.Column('file_size', sa.BigInteger(), nullable=True))

    # drama_render_task：对外 url + 指纹 + 体积（output_path 保留作落盘定位）
    op.add_column('drama_render_task', sa.Column('output_url', sa.String(length=512), nullable=False, server_default=''))
    op.add_column('drama_render_task', sa.Column('sha256', sa.String(length=128), nullable=True))
    op.add_column('drama_render_task', sa.Column('file_size', sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column('drama_render_task', 'file_size')
    op.drop_column('drama_render_task', 'sha256')
    op.drop_column('drama_render_task', 'output_url')

    op.drop_column('render_task', 'file_size')
    op.drop_column('render_task', 'sha256')

    op.drop_column('prod_timeline', 'version')
    op.drop_column('prod_timeline', 'file_size')
    op.drop_column('prod_timeline', 'sha256')

    op.drop_column('prod_shot', 'file_size')
    op.drop_column('prod_shot', 'sha256')
