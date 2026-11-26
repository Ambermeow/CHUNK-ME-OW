"""words: 新增 example_audio 列，存放例句发音的音频文件名（可空）

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-23
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("words",
                  sa.Column("example_audio", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("words", "example_audio")
