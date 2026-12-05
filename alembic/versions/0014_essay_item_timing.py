"""essay_session_items 每篇独立计时：started_at / duration_sec

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("essay_session_items",
                  sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("essay_session_items",
                  sa.Column("duration_sec", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("essay_session_items", "duration_sec")
    op.drop_column("essay_session_items", "started_at")