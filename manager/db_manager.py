from sqlalchemy import create_engine, MetaData, Table, select, insert, delete

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from models.data_structures import Mom

class DbManager:

    DB_FILE = Path(__file__).resolve().parent.parent / "data" / "work.db"

    def __init__(self):
        self.engine = create_engine(f"sqlite:///{self.DB_FILE.as_posix()}")
        self.metadata = MetaData()
        self.accounts = Table("accounts", self.metadata, autoload_with=self.engine)
        self.notes = Table("notes", self.metadata, autoload_with=self.engine)
        self.action_items = Table("action_items", self.metadata, autoload_with=self.engine)

    def get_accounts(self) -> list[str]:
        with self.engine.connect() as conn:
            return list(conn.execute(
                select(self.accounts.c.name).order_by(self.accounts.c.name)
            ).scalars())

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
