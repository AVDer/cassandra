import dotenv
import json
import os
import sys

from datetime import datetime
from openai import OpenAI

from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from models.data_structures import Mom


class MomParser:
    MODEL_NAME = "chat"

    SYSTEM_PROMPT = """You are sales administrator.
    You receive minutes of meetings in different formats.
    You need to help to formalize them.
    """

    NOTE_CONVERT_PROMPT = f"""
    This is a raw text MoM from the meeting. Parse it ant return in a structured form.
    If the year is not specified, use the curent year: {datetime.now().year}.
    If Account name is unknown put N/A.
    """

    def __init__(self):
        dotenv.load_dotenv()
        self.client = OpenAI(
                    base_url="http://localhost:4000",
                    api_key=os.getenv("LITELLM_MASTER_KEY"),
                    )
        with open(os.path.join(os.path.dirname(__file__), "../test_data/test_accounts.json"), "r") as file:
            accounts = [a["name"] for a in json.load(file)]   
        self.NOTE_CONVERT_PROMPT += ("Accounts list is: " + ", ".join(accounts))


    def parse(self, mom_text: str) -> Mom:
        messages = [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {"role": "user", "content": self.NOTE_CONVERT_PROMPT}
        ]

        messages.append({"role": "user", "content": mom_text})

        resp = self.client.chat.completions.parse(
            model=self.MODEL_NAME,
            messages=messages,
            response_format=Mom
        )

        # print(resp.usage)

        parse_result = resp.choices[0].message.content
        print("Parse result: "+ parse_result)

        return Mom.model_validate_json(parse_result)
        