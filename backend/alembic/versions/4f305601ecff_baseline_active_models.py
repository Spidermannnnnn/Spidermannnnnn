"""baseline active models（现役库基线锚点）

Revision ID: 4f305601ecff
Revises: 8820924ae6b6
Create Date: 2026-12-13 01:22:19.177942

背景：
    现役库是历史 `metadata.create_all` 梭出来的，结构以库为准。本基线只做版本锚点，
    **不回放任何 DDL**：autogenerate 曾把库里历史遗留的孤儿表（prod_character /
    prod_keyframe / prod_scene / shot_dup_guard / wallet_record_quarantine）与模型未
    声明的多列（drama.users.tenant_id / wallet.frozen 等）识别为差异，若直接 upgrade
    会 drop 丢数据。这些遗留先保留不动，确认废弃后再单独出 revision 清理。

    此后真正的模型变更（新表 / 新列 / 类型调整）一律走 `alembic revision --autogenerate`
    并人工核对，禁止再用 create_all 梭表。
"""
from typing import Sequence, Union

from alembic import op  # noqa: F401
import sqlalchemy as sa  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = '4f305601ecff'
down_revision: Union[str, Sequence[str], None] = '8820924ae6b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """现役库基线：不执行 DDL（结构以库为准）。"""
    pass


def downgrade() -> None:
    """基线回滚：不执行 DDL。"""
    pass
