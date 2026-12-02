# Northstar Retail Store Operations Assistant

Northstar is a fictional portfolio demo of an internal knowledge assistant for retail store associates. It helps an associate find relevant operating guidance, get a concise answer grounded in that guidance, and inspect the cited source. The sample business, policies, documents, and evaluation questions in this repository are fictional. No real-world business outcomes have been measured.

> [!WARNING]
> **Local demonstration only.** The backend and Knowledge Management routes have no authentication or authorization. They must not be exposed to a public network as-is. Run the backend on the local machine and use only fictional content. Do not upload real company, employee, customer, or confidential information.

## What is implemented

- **Assistant UI:** a Next.js interface for asking store procedure questions.
- **Hybrid retrieval:** BM25 keyword search and local FastEmbed embeddings query a persistent local Chroma store; Reciprocal Rank Fusion combines their ranked results.
- **Relevance gating and abstention:** configurable lexical and semantic thresholds filter weak matches before generation. If retrieval abstains, Gemini is not called. Gemini can also abstain when retrieved excerpts do not answer the specific question.
- **Grounded generation:** the FastAPI backend requests a structured answer from the Google Gemini Developer API. Generated citation IDs are checked against retrieved chunk IDs; citation metadata comes from backend retrieval results.
- **Knowledge Management:** a local HQ page lists Markdown documents and supports uploads, replacement, and activation/deactivation. Changes use the shared parser and indexing pipeline synchronously.
- **Document lifecycle:** Markdown frontmatter carries identity, version, status, effective dates, and other metadata. Re-indexing is idempotent; updates remove stale chunks from active retrieval. Replacement requires a new version value, but this demo does not keep a rollback or version-history archive.
- **Retrieval evaluation:** a small fictional dataset compares BM25-only, semantic-only, and hybrid retrieval. It does not measure the quality or safety of generated answers.

## Architecture and technology

The frontend is Next.js, React, and TypeScript. The backend is FastAPI and Pydantic. Retrieval uses `rank-bm25`, FastEmbed embeddings, Chroma `PersistentClient` for local vector storage, and Reciprocal Rank Fusion. Gemini structured generation is used only after retrieval passes the relevance gate. Markdown files with YAML frontmatter are the knowledge source; the local Chroma index and downloaded embedding model are generated artifacts, not repository content.

See [docs/architecture.md](docs/architecture.md), [docs/data-model.md](docs/data-model.md), and [docs/product-requirements.md](docs/product-requirements.md) for implementation details and product boundaries.

## Requirements

- Python 3.11 or newer
- Node.js 20.9 or newer and npm
- A Gemini Developer API key from Google AI Studio for answer generation

The Python requirements use bounded version ranges, not exact pins or a lock file. A fresh installation can resolve different compatible dependency versions over time. The frontend `package-lock.json` is retained and `npm ci` installs from that lockfile.

## Local setup

Run these commands from the project root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
npm ci --prefix frontend
if [ ! -e .env ]; then
  cp .env.example .env
else
  echo ".env already exists; leaving it unchanged."
fi
```

Add your Gemini key to the local `.env` file. The FastAPI application calls `python-dotenv`'s `load_dotenv()` once during startup, so it reads `.env` when launched from the project root. Alternatively, provide `GEMINI_API_KEY` in the backend process environment. Never commit or share `.env`; Git ignores it. `.env.example` contains configuration names and safe example defaults only.

`GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`. The local FastEmbed model and vector index are downloaded or created on first indexing and stored in local cache / `.local/chroma/`. They are not committed.

## Build or refresh the knowledge index

With `.venv` active, run from the project root:

```sh
python -m backend.app.indexing
```

The command parses Markdown documents under `data/documents/`, creates section-aware chunks, and synchronizes them to Chroma. Re-running it skips unchanged chunks and removes stale indexed chunks. Set `NORTHSTAR_EMBEDDING_MODEL` consistently for indexing and API runtime if you choose a model other than the default.

## Run locally

Start the backend in one terminal from the project root:

```sh
source .venv/bin/activate
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in another terminal:

```sh
npm run dev --prefix frontend
```

Open <http://localhost:3000>. The API is at <http://localhost:8000>; its interactive documentation is at <http://localhost:8000/docs>. Build the knowledge index before asking questions. Answer generation requires a valid Gemini API key and network access to the Gemini Developer API; provider availability and quotas apply.

## Knowledge Management

Open <http://localhost:3000/admin/knowledge>. The page displays the local Markdown library and supports adding a new document, replacing an existing document, and activating or deactivating it. Uploads are limited to UTF-8 Markdown files up to 1 MB and must follow the existing YAML frontmatter conventions. The backend checks filenames and document metadata, prevents duplicate uploads, and runs indexing synchronously. The UI reports success only after indexing succeeds.

When replacing a document, keep its `document_id` and increase its `version`. The source file is replaced in place; previous content is not retained for rollback. Deactivated documents remain on disk but are excluded from active retrieval.

## Evaluation and configuration

Run the retrieval evaluation with:

```sh
python -m backend.app.evaluate
```

The runner compares BM25-only, semantic-only, and hybrid search against `data/evaluation/questions.json`. It reports Hit Rate@5, MRR, source precision, abstention precision/recall, and the false-abstention rate for answerable questions. This small fictional set is a development aid, not evidence of production accuracy or real-world impact.

Optional retrieval settings are listed in `.env.example`: `NORTHSTAR_MIN_BM25_SCORE`, `NORTHSTAR_MIN_BM25_QUERY_COVERAGE`, `NORTHSTAR_MIN_SEMANTIC_SIMILARITY`, `NORTHSTAR_RRF_K`, and `NORTHSTAR_CANDIDATE_LIMIT`. These are configurable starting thresholds, not confidence probabilities; review their effects against the evaluation cases.

## Validation

Run backend tests from the project root with the virtual environment active:

```sh
pytest
```

Build the frontend for production with:

```sh
npm run build --prefix frontend
```

Frontend automated tests are not currently configured. The production build checks compilation, Next.js page generation, and TypeScript validity.

## Project layout

- `backend/app/`: FastAPI routes, document parsing, indexing, hybrid retrieval, and Gemini generation.
- `backend/tests/`: backend unit and integration tests using local fixtures/mocks.
- `frontend/`: Next.js associate and Knowledge Management interfaces.
- `data/documents/`: fictional Markdown operating policies and procedures.
- `data/evaluation/`: fictional, human-reviewable retrieval questions.
- `docs/`: architecture, data model, and product requirements.

## Limitations

- This is a local demo with no authentication, authorization, shared database, or multi-user coordination.
- The sample documents and evaluation data are fictional and limited in size. Retrieval metrics do not establish generated-answer correctness; that needs a reviewed answer-grounding evaluation.
- The assistant has no POS, inventory, employee, or other live business-system integration.
- The index and embedding model are local generated artifacts. A fresh setup may download the model and requires enough disk space and network access.
- Python dependencies are bounded but not exactly locked; frontend dependencies are locked by `frontend/package-lock.json`.
- No business outcomes or production readiness have been demonstrated.
