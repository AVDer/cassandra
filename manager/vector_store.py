"""Index MoMs in Qdrant for semantic search.

Each MoM becomes one or more points. Its text plus action items is split into chunks of at
most CHUNK_SIZE characters; a typical MoM fits in a single chunk. Every chunk is embedded
together with a short header (account, title, date), so it stays meaningful on its own.
"""
import os
import re
import sys
import uuid
from pathlib import Path

import dotenv
from openai import OpenAI
from qdrant_client import QdrantClient, models

sys.path.append(str(Path(__file__).resolve().parent.parent))

# ~1500 characters is ~350-400 tokens: well inside nomic-embed-text's context (Ollama
# silently truncates longer input) and small enough to keep retrieval specific.
CHUNK_SIZE = 1500
CHUNK_OVERLAP = 200

# Split at the coarsest boundary that makes the pieces fit: paragraphs, lines, sentences, words.
SEPARATORS = [re.compile(p) for p in (r"\n\s*\n", r"\n", r"(?<=[.!?;])\s+", r"\s+")]


def _spans(text: str, start: int, end: int, size: int, level: int = 0) -> list[tuple[int, int]]:
    """Cut text[start:end] into consecutive spans of at most `size` characters."""
    if end - start <= size:
        return [(start, end)]
    if level == len(SEPARATORS):
        return [(i, min(i + size, end)) for i in range(start, end, size)]
    cuts = [m.end() for m in SEPARATORS[level].finditer(text, start, end) if start < m.end() < end]
    bounds = [start, *cuts, end]
    return [s for a, b in zip(bounds, bounds[1:]) for s in _spans(text, a, b, size, level + 1)]


def split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into chunks of at most `size` characters, overlapping by up to `overlap`."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    chunks = []
    current: list[tuple[int, int]] = []
    for span in _spans(text, 0, len(text), size):
        if current and span[1] - current[0][0] > size:
            chunks.append(text[current[0][0]:current[-1][1]].strip())
            # Carry the trailing pieces into the next chunk, as long as they fit the overlap.
            current = [s for s in current if current[-1][1] - s[0] <= overlap]
            while current and span[1] - current[0][0] > size:
                current.pop(0)
        current.append(span)
    if current:
        chunks.append(text[current[0][0]:current[-1][1]].strip())
    return chunks


class VectorStore:
    COLLECTION = "moms"
    EMBED_MODEL = "local-embed"
    # nomic-embed-text expects task prefixes on its input.
    DOC_PREFIX = "search_document: "
    QUERY_PREFIX = "search_query: "
    POINT_NAMESPACE = uuid.UUID("6f1c2b0e-5d1a-4c8e-9b7e-3a2f0c9d8e71")

    def __init__(self):
        dotenv.load_dotenv()
        # Inside docker compose these point at the litellm and qdrant services.
        self.llm = OpenAI(
            base_url=os.getenv("LITELLM_URL", "http://localhost:4000"), api_key=os.getenv("LITELLM_MASTER_KEY"),
        )
        self.qdrant = QdrantClient(
            url=os.getenv("QDRANT_URL", "http://localhost:6333"), api_key=os.getenv("QDRANT_API_KEY"),
        )

    def _embed(self, texts: list[str]) -> list[list[float]]:
        resp = self.llm.embeddings.create(model=self.EMBED_MODEL, input=texts)
        return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]

    def _ensure_collection(self, dim: int):
        if not self.qdrant.collection_exists(self.COLLECTION):
            self.qdrant.create_collection(
                self.COLLECTION,
                vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
            )
            self.qdrant.create_payload_index(self.COLLECTION, "note_id", models.PayloadSchemaType.INTEGER)
            self.qdrant.create_payload_index(self.COLLECTION, "account", models.PayloadSchemaType.KEYWORD)

    @staticmethod
    def _body(mom: dict) -> str:
        body = mom["text"].strip()
        if mom["action_items"]:
            items = "\n".join(f"- {ai['assignee']}: {ai['text']}" for ai in mom["action_items"])
            body += f"\n\nAction items:\n{items}"
        return body

    def _points(self, mom: dict) -> list[models.PointStruct]:
        header = f"Account: {mom['account']}\nTitle: {mom['title']}\nDate: {mom['meeting_date']}\n\n"
        chunks = split_text(self._body(mom))
        vectors = self._embed([self.DOC_PREFIX + header + c for c in chunks])
        self._ensure_collection(len(vectors[0]))
        return [
            models.PointStruct(
                id=str(uuid.uuid5(self.POINT_NAMESPACE, f"{mom['id']}:{i}")),
                vector=vector,
                payload={
                    "note_id": mom["id"],
                    "chunk_index": i,
                    "chunk_count": len(chunks),
                    "account": mom["account"],
                    "title": mom["title"],
                    "meeting_date": str(mom["meeting_date"]),
                    "text": chunk,
                },
            )
            for i, (chunk, vector) in enumerate(zip(chunks, vectors))
        ]

    def sync(self, moms: list[dict]) -> dict:
        """Make the collection mirror `moms` (as returned by DbManager.list_moms).

        Re-indexes every MoM (its old chunks are replaced) and drops points of notes that no
        longer exist. Returns {"moms": n, "chunks": n}.
        """
        total = 0
        for mom in moms:
            points = self._points(mom)
            self.qdrant.delete(
                self.COLLECTION,
                points_selector=models.Filter(must=[
                    models.FieldCondition(key="note_id", match=models.MatchValue(value=mom["id"])),
                ]),
            )
            self.qdrant.upsert(self.COLLECTION, points=points)
            total += len(points)

        if self.qdrant.collection_exists(self.COLLECTION):
            ids = [m["id"] for m in moms]
            stale = models.Filter(must_not=[
                models.FieldCondition(key="note_id", match=models.MatchAny(any=ids)),
            ]) if ids else models.Filter()
            self.qdrant.delete(self.COLLECTION, points_selector=stale)
        return {"moms": len(moms), "chunks": total}

    def search(self, query: str, limit: int = 5, account: str | None = None) -> list[models.ScoredPoint]:
        """Best-matching chunk of each of the `limit` most relevant MoMs, best first."""
        if not self.qdrant.collection_exists(self.COLLECTION):
            return []
        vector = self._embed([self.QUERY_PREFIX + query])[0]
        query_filter = models.Filter(must=[
            models.FieldCondition(key="account", match=models.MatchValue(value=account)),
        ]) if account else None
        # Group by note so a long MoM with several matching chunks shows up once.
        result = self.qdrant.query_points_groups(
            self.COLLECTION, query=vector, group_by="note_id", limit=limit, group_size=1,
            query_filter=query_filter,
        )
        return [group.hits[0] for group in result.groups]


if __name__ == "__main__":
    store = VectorStore()
    for p in store.search(" ".join(sys.argv[1:]) or "pricing discussion"):
        print(f"{p.score:.3f}  note #{p.payload['note_id']} [{p.payload['account']}] {p.payload['title']}")
