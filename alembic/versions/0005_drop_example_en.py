"""words: 删除 example_en，例句英文统一用老列 ex，中文释义保留 example_cn

- 兜底：ex 为空而 example_en 有值的行先搬回 ex（当前数据无此情况）
- SQLite 3.35+ 原生支持 DROP COLUMN

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-04
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE words SET ex = example_en "
        "WHERE (ex IS NULL OR ex = '') "
        "AND example_en IS NOT NULL AND example_en != ''"
    ))
    op.drop_column("words", "example_en")


def downgrade() -> None:
    op.add_column("words", sa.Column("example_en", sa.String(1024), nullable=True))
