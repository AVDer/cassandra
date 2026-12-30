"""The database schema. Alembic migrations in manager/migrations/ create and evolve it.

Change a table here, then generate a migration from the repo root:
    .venv/Scripts/alembic revision --autogenerate -m "describe the change"
and review the generated file before committing it.
"""
from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table, Text

metadata = MetaData()

accounts = Table(
    "accounts",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", Text(30), nullable=False),
)

notes = Table(
    "notes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("text", Text),
    Column("account_id", Integer, ForeignKey("accounts.id")),
    Column("title", Text),
    Column("date", Text),  # ISO date string
)

action_items = Table(
    "action_items",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("note_id", Integer, ForeignKey("notes.id"), nullable=False),
    Column("assignee", Text),
    Column("text", Text),
)
