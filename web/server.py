"""MoM review UI: upload/paste a raw MoM, parse it with the LLM, edit, save to DB.

Run from the repo root:
    .venv/Scripts/python -m uvicorn web.server:app --reload
"""
from pathlib import Path

import openai
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import NoResultFound

from agent.note_parser import MomParser
from manager.db_manager import DbManager
from models.data_structures import Mom

STATIC_DIR = Path(__file__).resolve().parent / "static"

db = DbManager()
parser = MomParser(accounts=db.get_accounts())

app = FastAPI(title="Cassandra MoM")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ParseRequest(BaseModel):
    text: str


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/accounts")
def get_accounts() -> list[str]:
    return db.get_accounts()


@app.post("/api/parse")
def parse_mom(req: ParseRequest) -> Mom:
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="MoM text is empty")
    try:
        return parser.parse(req.text)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"LLM returned data that doesn't match the schema: {e}")
    except openai.OpenAIError as e:
        raise HTTPException(status_code=502, detail=f"LLM request failed: {e}")


@app.post("/api/moms")
def save_mom(mom: Mom) -> dict:
    try:
        note_id = db.add_mom(mom)
    except NoResultFound:
        raise HTTPException(status_code=400, detail=f"Unknown account: {mom.account!r}")
    return {"id": note_id}
