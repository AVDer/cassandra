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
    #MODEL_NAME = "chat"
    #MODEL_NAME = "inkling"
    MODEL_NAME = "orin"

    SYSTEM_PROMPT = (
        "You are a sales administrator. You receive raw, messy meeting minutes (MoMs) "
        "and turn them into clean, structured records without losing any information."
    )

    INSTRUCTIONS = """Convert the raw MoM below into the structured format. Fill the fields as follows:

- title: a short caption of the meeting (account + meeting type), e.g. "Uranus - kickoff".
- meeting_date: the meeting date as YYYY-MM-DD. If the year is missing, use {year}.
- account: exactly one name from this list: {accounts}. If none matches, use "N/A".
- text: the FULL minutes. Rewrite the notes into clear, complete sentences and keep EVERY fact:
  topics discussed, problems, numbers, deadlines, participants, decisions, open questions and next steps.
  Expand abbreviations and shorthand. The text must be at least as long as the raw notes, usually longer.
  Do not shorten it, do not summarize it, and never put only the title here.
  Action items must also be mentioned in the text, even though they are listed separately.
- action_items: every task someone has to do, with the assignee's name and the task.
  "AI:", "TODO:", "->" and "next steps" usually mark action items. If the assignee is "me" or unclear, use "N/A".

Raw MoM:
<mom>
{mom}
</mom>"""

    def __init__(self, accounts: list[str] | None = None):
        dotenv.load_dotenv()
        self.client = OpenAI(
                    base_url="http://localhost:4000",
                    api_key=os.getenv("LITELLM_MASTER_KEY"),
                    )
        if accounts is None:
            with open(os.path.join(os.path.dirname(__file__), "../test_data/test_accounts.json"), "r") as file:
                accounts = [a["name"] for a in json.load(file)]
        self.accounts = accounts


    def parse(self, mom_text: str) -> Mom:
        prompt = self.INSTRUCTIONS.format(
            year=datetime.now().year,
            accounts=", ".join(self.accounts),
            mom=mom_text.strip(),
        )
        messages = [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        resp = self.client.chat.completions.parse(
            model=self.MODEL_NAME,
            messages=messages,
            response_format=Mom,
            # The stop token is specific to the inkling model.
            stop=["<|content_model_end_sampling|>"] if self.MODEL_NAME == "inkling" else None,
        )

        message = resp.choices[0].message
        if message.parsed is not None:
            return message.parsed
        return Mom.model_validate_json(message.content)
