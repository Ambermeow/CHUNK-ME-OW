"""analytics exercise: 背诵计时 + 按天锻炼记录

- practice_sessions 加 started_at / duration_sec（可空，历史会话无计时）
- 新建 exercise_log（user_id + date 唯一，按天记锻炼；source 区分 logged/recalled）

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("practice_sessions",
                  sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("practice_sessions",
                  sa.Column("duration_sec", sa.Integer(), nullable=True))

    op.create_table(
        "exercise_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(),
                  sa.ForeignKey("users.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("time_of_day", sa.String(8), nullable=True),
        sa.Column("duration_min", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(255), nullable=True),
        sa.Column("source", sa.String(8), nullable=False, server_default="logged"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "date"),
    )
    op.create_index("ix_exercise_log_user_id", "exercise_log", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_exercise_log_user_id", "exercise_log")
    op.drop_table("exercise_log")
    op.drop_column("practice_sessions", "duration_sec")
    op.drop_column("practice_sessions", "started_at")