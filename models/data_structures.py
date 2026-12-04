from datetime import date
from pydantic import BaseModel, Field

class ActionItem(BaseModel):
    assignee: str = Field(description="Name of the person, to whom the action item is assigned")
    text: str = Field(description="Action item text")

class Mom(BaseModel):
    title: str = Field(description="Caption of the meeting")
    meeting_date: date = Field(description="Meeting date, YYYY-MM-DD")
    account: str = Field(description="Account name")
    text: str = Field(description="Meeting minutes text")
    action_items: list[ActionItem] = Field(description="List of action items")
