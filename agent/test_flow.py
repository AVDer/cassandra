import os
import sys
import json

from note_parser import MomParser
from manager.db_manager import DbManager

from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from models.data_structures import Mom

parser = MomParser()


with open(os.path.join(os.path.dirname(__file__), "../test_data/test_moms.json"), "r") as file:
    moms = json.load(file)        
    for mom in moms:
        result = parser.parse(mom)
        print(result)

'''
db_manager = DbManager()

db_manager.clear_moms()

with open(os.path.join(os.path.dirname(__file__), "../test_data/test_parsed_moms.json"), "r") as file:
    moms = json.load(file)        
    for mom in moms:
        db_manager.add_mom(Mom.model_validate_json(json.dumps(mom)))
'''