import sqlite3

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from models.data_structures import Mom

class DbManager:

    DB_FILE = 'data/work.db'

    def __init__(self):
        self.accounts_number = 0

    def clear_database(self):
        connection = sqlite3.connect(self.DB_FILE)
        cursor = connection.cursor()

        tables = [table[0] for table in cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]

        for table in tables:
            cursor.execute(f"DELETE from {table}")

        connection.commit()
        connection.close()

    def add_mom(self, mom: Mom):
        connection = sqlite3.connect(self.DB_FILE)
        cursor = connection.cursor()

        command = f"INSERT INTO notes (date, title, text) VALUES ('{mom.meeting_date}', '{mom.title}', '{mom.text}')"
        print("Add MoM:" + command)
        cursor.execute(command)

        connection.commit()
        connection.close()
