"""essays.prompt: 范文对应的 WE 题目 prompt（背诵 cue）

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("essays", sa.Column("prompt", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("essays", "prompt")
