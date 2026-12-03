import sqlite3

from ..composition.data_structures import Mom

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
                
        cursor.execute(f"INSERT INTO notes (date, title, text) VALUES ('{mom.meeting_date}', '{mom.title}', '{mom.text}')")

        connection.commit()
        connection.close()
