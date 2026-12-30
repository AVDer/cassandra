# Cassandra

Cassandra turns raw, messy sales meeting minutes (MoMs) into structured records. You paste or upload a note such as:

```text
venus call 18/11
they want the playlist sync fixed before xmas, otherwise escalation. Marta will send crash logs tmrw. we need to check if it's the same bug as last month -> Andrii
```

A local LLM extracts the title, meeting date, customer account, readable minutes and action items. You review and correct the result in a web form, then save it to a SQLite database.

> Early-stage experiment. Qdrant is set up for future semantic search over the notes but isn't used by the app yet.

## How it works

```text
browser (web/static)  ──►  FastAPI (web/server.py)  ──►  LiteLLM proxy :4000  ──►  Ollama (local models)
                                    │
                                    └──►  SQLite (data/db/work.db)
```

- **LiteLLM** gives the app one OpenAI-compatible endpoint. Model aliases (`chat`, `inkling`, `local-embed`) are mapped to Ollama models in `config/litellm-config.yaml`.
- **Parsing** uses structured output: the LLM fills the `Mom` Pydantic model in `models/data_structures.py` directly.
- **Database:** `data/db/work.db` holds `accounts`, `notes` and `action_items`. It is local data and gitignored. The schema is defined in `manager/db_schema.py` and created by Alembic migrations (`manager/migrations/`), which run on startup, so a missing DB is created empty. Seed the accounts with `scripts/feed_test_data.py`.

## Prerequisites

- Python 3.14 (the version the project venv uses)
- Docker with Docker Compose
- An Ollama server with these models pulled: `qwen3:8b`, `inkling-2-mini`, `nomic-embed-text`. Set its address in `config/litellm-config.yaml` (`api_base`).

## Setup

1. Create a virtual environment and install the dependencies:

   ```sh
   python -m venv .venv
   .venv/Scripts/python -m pip install -r requirements.txt   # Windows
   # .venv/bin/python -m pip install -r requirements.txt     # Linux/macOS
   ```

2. Create a `.env` file in the repo root:

   ```env
   LITELLM_MASTER_KEY=sk-choose-a-key
   QDRANT_API_KEY=choose-a-key
   ```

3. Start LiteLLM and Qdrant:

   ```sh
   docker compose up -d
   ```

4. Check that the LLM is reachable:

   ```sh
   .venv/Scripts/python agent/test_connection.py
   ```

## Usage

Start the web app from the repo root:

```sh
.venv/Scripts/python -m uvicorn web.server:app --reload
```

Open <http://localhost:8000>, then:

1. **Input:** upload a `.txt` or `.md` file, or paste the MoM text, and click **Parse**. On a local model this can take a few minutes.
2. **Review:** check and edit the extracted fields.
   - If the account couldn't be detected, it is highlighted and must be picked from the list.
   - Action items can be edited, added or removed.
3. **Confirm & save:** the note and its action items are written to `data/db/work.db`.

### API

| Method | Path | Body | Returns |
|---|---|---|---|
| `GET` | `/api/accounts` | none | list of account names |
| `POST` | `/api/parse` | `{"text": "<raw MoM>"}` | parsed `Mom` |
| `POST` | `/api/moms` | `Mom` | `{"id": <note id>}` |

FastAPI's interactive docs are at <http://localhost:8000/docs>.

## Project layout

| Path | Contents |
|---|---|
| `agent/` | `MomParser` (LLM parsing) and smoke-test scripts |
| `manager/` | `DbManager`, database access via SQLAlchemy Core |
| `models/` | Pydantic models `Mom` and `ActionItem` |
| `web/` | FastAPI server and the HTML/JS frontend |
| `scripts/` | test data seeding (`feed_test_data.py` clears the DB) |
| `test_data/` | sample accounts and messy sample MoMs |
| `config/` | LiteLLM model configuration |

## Development scripts

Run these from the repo root:

- `agent/test_flow.py`: parses every sample MoM in `test_data/test_moms.json`.
- `agent/test_qdrant.py`: smoke-tests Qdrant.
- `scripts/feed_test_data.py`: **clears all tables** and re-seeds the accounts.

## License

MIT, see [LICENSE](LICENSE).
