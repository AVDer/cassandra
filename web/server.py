"""MoM review UI: upload/paste a raw MoM (text, or a photo of handwritten notes),
parse it with the LLM, edit, save to DB.

Run from the repo root:
    .venv/Scripts/python -m uvicorn web.server:app --reload
"""
import base64
import binascii
import re
from pathlib import Path

import openai
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from sqlalchemy.exc import NoResultFound

from agent.mom_recognizer import MomRecognizer
from agent.note_parser import MomParser
from manager.db_manager import DbManager
from manager.vector_store import VectorStore
from models.data_structures import Mom

STATIC_DIR = Path(__file__).resolve().parent / "static"

db = DbManager()
parser = MomParser(accounts=db.get_accounts())
recognizer = MomRecognizer()
vector_store = VectorStore()

MAX_IMAGE_BYTES = 20 * 1024 * 1024
DATA_URL_RE = re.compile(r"^data:(?P<mime>image/[\w.+-]+);base64,(?P<data>.+)$", re.DOTALL)

app = FastAPI(title="Cassandra MoM")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ParseRequest(BaseModel):
    text: str


class RecognizeRequest(BaseModel):
    image: str  # data URL: data:image/jpeg;base64,...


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


@app.post("/api/recognize")
def recognize_mom(req: RecognizeRequest) -> dict:
    match = DATA_URL_RE.match(req.image)
    if not match:
        raise HTTPException(status_code=400, detail="Image must be a base64 data URL")
    mime = match["mime"]
    if mime not in MomRecognizer.SUPPORTED_TYPES:
        raise HTTPException(status_code=415, detail=f"Unsupported image type: {mime}")
    try:
        image = base64.b64decode(match["data"], validate=True)
    except binascii.Error:
        raise HTTPException(status_code=400, detail="Image is not valid base64")
    if len(image) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large")
    try:
        text = recognizer.recognize(image, mime)
    except openai.OpenAIError as e:
        raise HTTPException(status_code=502, detail=f"Recognition request failed: {e}")
    if not text:
        raise HTTPException(status_code=422, detail="No text was recognized in the image")
    return {"text": text}


class MomRecord(Mom):
    id: int


@app.get("/api/moms")
def list_moms() -> list[MomRecord]:
    return db.list_moms()


@app.post("/api/moms")
def save_mom(mom: Mom) -> dict:
    try:
        note_id = db.add_mom(mom)
    except NoResultFound:
        raise HTTPException(status_code=400, detail=f"Unknown account: {mom.account!r}")
    return {"id": note_id}


@app.post("/api/qdrant/sync")
def sync_qdrant() -> dict:
    """Index all saved MoMs in Qdrant (replacing their previous chunks)."""
    try:
        return vector_store.sync(db.list_moms())
    except openai.OpenAIError as e:
        raise HTTPException(status_code=502, detail=f"Embedding request failed: {e}")
    except (UnexpectedResponse, ResponseHandlingException) as e:
        raise HTTPException(status_code=502, detail=f"Qdrant request failed: {e}")


class SearchHit(BaseModel):
    id: int  # note id
    score: float
    chunk: str  # the best-matching part of the MoM
    chunk_count: int  # > 1 if the MoM was split


@app.get("/api/search")
def search_moms(q: str, account: str | None = None, limit: int = 5) -> list[SearchHit]:
    """Semantic search over the MoMs indexed in Qdrant."""
    if not q.strip():
        raise HTTPException(status_code=400, detail="Search query is empty")
    try:
        hits = vector_store.search(q.strip(), limit=limit, account=account or None)
    except openai.OpenAIError as e:
        raise HTTPException(status_code=502, detail=f"Embedding request failed: {e}")
    except (UnexpectedResponse, ResponseHandlingException) as e:
        raise HTTPException(status_code=502, detail=f"Qdrant request failed: {e}")
    return [SearchHit(
        id=h.payload["note_id"], score=h.score, chunk=h.payload["text"], chunk_count=h.payload["chunk_count"],
    ) for h in hits]
