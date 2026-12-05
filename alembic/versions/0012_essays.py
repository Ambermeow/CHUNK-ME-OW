"""essays: WE 范文背诵（整篇输入·逐段批改·艾宾浩斯每日2新）

- essays / essay_paragraphs / essay_progress / essay_sessions / essay_session_items

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "essays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("valid_flag", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("added_on", sa.Date(), nullable=False),
    )
    op.create_index("ix_essays_user_id", "essays", ["user_id"])

    op.create_table(
        "essay_paragraphs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("essay_id", sa.Integer(), sa.ForeignKey("essays.id"), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("text", sa.Text(), nullable=False),
        sa.UniqueConstraint("essay_id", "sort"),
    )
    op.create_index("ix_essay_paragraphs_essay_id", "essay_paragraphs", ["essay_id"])

    op.create_table(
        "essay_progress",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("essay_id", sa.Integer(), sa.ForeignKey("essays.id"), nullable=False),
        sa.Column("started", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("started_on", sa.Date(), nullable=True),
        sa.Column("phase", sa.String(8), nullable=True),
        sa.Column("cycle_start", sa.Date(), nullable=True),
        sa.Column("last_done", sa.Date(), nullable=True),
        sa.Column("s1", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("s2", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("s4", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("s7", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("s15", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("mastered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("user_id", "essay_id"),
    )
    op.create_index("ix_essay_progress_user_id", "essay_progress", ["user_id"])

    op.create_table(
        "essay_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("one_shot", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "date"),
    )
    op.create_index("ix_essay_sessions_user_id", "essay_sessions", ["user_id"])

    op.create_table(
        "essay_session_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Integer(),
                  sa.ForeignKey("essay_sessions.id"), nullable=False),
        sa.Column("essay_id", sa.Integer(), sa.ForeignKey("essays.id"), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("one_shot", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("accuracy", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status_before", sa.String(8), nullable=True),
        sa.Column("status_after", sa.String(8), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
    )
    op.create_index("ix_essay_session_items_session_id", "essay_session_items", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_essay_session_items_session_id", "essay_session_items")
    op.drop_table("essay_session_items")
    op.drop_index("ix_essay_sessions_user_id", "essay_sessions")
    op.drop_table("essay_sessions")
    op.drop_index("ix_essay_progress_user_id", "essay_progress")
    op.drop_table("essay_progress")
    op.drop_index("ix_essay_paragraphs_essay_id", "essay_paragraphs")
    op.drop_table("essay_paragraphs")
    op.drop_index("ix_essays_user_id", "essays")
    op.drop_table("essays")
