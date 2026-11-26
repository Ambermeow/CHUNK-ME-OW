"""words: 新增 note 列，存放备注内容（可空）

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-23
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("words",
                  sa.Column("note", sa.String(1024), nullable=True))


def downgrade() -> None:
    op.drop_column("words", "note")
