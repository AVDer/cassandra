from note_parser import MomParser
from manager.db_manager import DbManager

parser = MomParser()

result = parser.parse("venus call 18/11\nthey want the playlist sync fixed before xmas, otherwise escalation. Marta will send crash logs tmrw. we need to check if it's the same bug as last month -> Andrii")

db_manager = DbManager()

db_manager.clear_database
db_manager.add_mom(result)

print(result)