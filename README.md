# Northstar Retail Store Operations Assistant

A fictional portfolio project for helping retail store employees find current, traceable operational guidance. All policies and business data in this repository are fictional.

## Current status

Milestone 0 foundation plus an initial scaffold: the web app provides a simple chat shell and the API exposes health and knowledge-question endpoints. Retrieval currently uses a small local keyword baseline; LLM and semantic search are not connected yet.

## Prerequisites

- Python 3.11 or newer (Python 3.13 is available in the current environment)
- Node.js 20.9 or newer (Node.js 22 is available)
- npm

No global installation is needed to work on the scaffold. Install project dependencies from the project root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
npm install --prefix frontend
```

Copy `.env.example` to `.env` before configuring an LLM. Never commit `.env` or API keys. No API key is required for the local keyword baseline.

## Run locally

In one terminal, from the project root:

```sh
source .venv/bin/activate
uvicorn backend.app.main:app --reload --port 8000
```

In another terminal:

```sh
npm run dev --prefix frontend
```

Open http://localhost:3000. The API is at http://localhost:8000 and its interactive docs are at http://localhost:8000/docs.

## Project layout

- `frontend/`: Next.js + TypeScript user interface.
- `backend/app/`: FastAPI application and retrieval orchestration.
- `data/documents/`: fictional, versioned source documents.
- `data/evaluation/`: a small, human-reviewable question set for later evaluation.
- `docs/`: product requirements, architecture, and initial data model.

## Milestones

1. Foundation and runnable scaffold (current): establish product boundaries, structure, local API, and source material.
2. Knowledge assistant: ingestion, hybrid retrieval, grounded OpenAI answers, citations, and polished chat experience.
3. Quality and enterprise readiness: measured evaluation, version and metadata filtering, access design, and traceability.
4. Operational intelligence: consider simulated tools, training, and manager insights after the core assistant is reliable.

## Product boundary

The assistant supports employee judgment; it does not replace a manager, policy owner, point-of-sale system, or inventory system. It must say when approved source material does not answer a question, and it must identify the relevant fictional source and version when it does.
