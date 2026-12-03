"""word_progress: 新增 started_on（首次开始练习日），新词上限当天差额扣减用

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-02
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("word_progress",
                  sa.Column("started_on", sa.Date(), nullable=True))
    # 回填：取已知最早练习日（cycle_start 或 last_done）；
    # 纯回炉词（两者皆空）留 NULL——必为历史词，不会被误计为"今天开始"。
    op.execute("UPDATE word_progress "
               "SET started_on = COALESCE(cycle_start, last_done)")


def downgrade() -> None:
    op.drop_column("word_progress", "started_on")
