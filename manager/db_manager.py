import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, insert, delete

sys.path.append(str(Path(__file__).resolve().parent.parent))
from manager import db_schema
from models.data_structures import Mom

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
BASELINE_REVISION = "0001"


class DbManager:

    # The DB is local data and not in git. CASSANDRA_DB overrides the path.
    DB_FILE = Path(os.environ.get("CASSANDRA_DB")
                   or Path(__file__).resolve().parent.parent / "data" / "db" / "work.db")

    def __init__(self):
        self.DB_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(self.database_url())
        self.migrate()
        self.accounts = db_schema.accounts
        self.notes = db_schema.notes
        self.action_items = db_schema.action_items

    @classmethod
    def database_url(cls) -> str:
        return f"sqlite:///{cls.DB_FILE.as_posix()}"

    def migrate(self):
        """Create the DB if it is missing and upgrade it to the latest migration."""
        config = Config()
        config.set_main_option("script_location", MIGRATIONS_DIR.as_posix())
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            tables = set(inspect(conn).get_table_names())
            if "accounts" in tables and "alembic_version" not in tables:
                # A DB from before migrations existed: its schema is the baseline revision.
                command.stamp(config, BASELINE_REVISION)
            command.upgrade(config, "head")

    def get_accounts(self) -> list[str]:
        with self.engine.connect() as conn:
            return list(conn.execute(
                select(self.accounts.c.name).order_by(self.accounts.c.name)
            ).scalars())

    def list_moms(self) -> list[dict]:
        """All notes with account name and action items, newest meeting first."""
        with self.engine.connect() as conn:
            notes = conn.execute(
                select(
                    self.notes.c.id,
                    self.notes.c.title,
                    self.notes.c.date.label("meeting_date"),
                    self.accounts.c.name.label("account"),
                    self.notes.c.text,
                )
                .select_from(self.notes.outerjoin(self.accounts, self.notes.c.account_id == self.accounts.c.id))
                .order_by(self.notes.c.date.desc(), self.notes.c.id.desc())
            ).mappings().all()
            items = conn.execute(
                select(self.action_items.c.note_id, self.action_items.c.assignee, self.action_items.c.text)
                .order_by(self.action_items.c.id)
            ).mappings().all()

        by_note: dict[int, list[dict]] = {}
        for ai in items:
            by_note.setdefault(ai["note_id"], []).append({"assignee": ai["assignee"], "text": ai["text"]})
        return [{**note, "action_items": by_note.get(note["id"], [])} for note in notes]

    def clear_moms(self):
        with self.engine.begin() as conn:
            conn.execute(delete(self.action_items))
            conn.execute(delete(self.notes))

    def add_mom(self, mom: Mom) -> int:
        """Insert the note and its action items in one transaction.

        Raises sqlalchemy.exc.NoResultFound if mom.account is not a known account.
        """
        with self.engine.begin() as conn:
            account_id = conn.execute(
                select(self.accounts.c.id).where(self.accounts.c.name == mom.account)
            ).scalar_one()

            note_id = conn.execute(
                insert(self.notes)
                .values(date=mom.meeting_date.isoformat(), title=mom.title, text=mom.text, account_id=account_id)
                .returning(self.notes.c.id)
            ).scalar_one()

            if mom.action_items:
                conn.execute(
                    insert(self.action_items),
                    [{"note_id": note_id, "assignee": ai.assignee, "text": ai.text} for ai in mom.action_items],
                )

            return note_id
