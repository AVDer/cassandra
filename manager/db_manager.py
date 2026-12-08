from sqlalchemy import create_engine, event, MetaData, Table, select, insert, delete

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from models.data_structures import Mom

class DbManager:

    DB_FILE = 'data/work.db'

    def __init__(self):
        self.accounts_number = 0
        self.engine = create_engine(f"sqlite:///{self.DB_FILE}")
        self.metadata = MetaData()
        self.accounts = Table("accounts", self.metadata, autoload_with=self.engine)
        self.notes = Table("notes", self.metadata, autoload_with=self.engine)

    def clear_moms(self):
        with self.engine.begin() as conn:
            conn.execute(delete(self.notes))

    def add_mom(self, mom: Mom) -> int:
        with self.engine.begin() as conn:
            account_id = conn.execute(
                select(self.accounts.c.id).where(self.accounts.c.name == mom.account)
            ).scalar_one()

            return conn.execute(
                insert(self.notes)
                .values(date=mom.meeting_date, title=mom.title, text=mom.text, account_id=account_id)
                .returning(self.notes.c.id)
            ).scalar_one()
