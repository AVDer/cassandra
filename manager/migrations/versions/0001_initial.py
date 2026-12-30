"""Initial schema: accounts, notes, action_items.

This matches the schema of the data/work.db that used to be committed, so an existing
DB without an alembic_version table is stamped at this revision instead of re-created.

Revision ID: 0001
Revises:
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.Text(30), nullable=False),
    )
    op.create_table(
        "notes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("text", sa.Text),
        sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id")),
        sa.Column("title", sa.Text),
        sa.Column("date", sa.Text),
    )
    op.create_table(
        "action_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("note_id", sa.Integer, sa.ForeignKey("notes.id"), nullable=False),
        sa.Column("assignee", sa.Text),
        sa.Column("text", sa.Text),
    )


def downgrade():
    op.drop_table("action_items")
    op.drop_table("notes")
    op.drop_table("accounts")
