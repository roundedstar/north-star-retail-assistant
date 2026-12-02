# Proposed architecture

## Initial shape

```text
Next.js + TypeScript browser UI
          │ HTTP / JSON
          ▼
FastAPI question orchestration
  ├─ document catalog and ingestion
  ├─ hybrid retriever (keyword + semantic)
  ├─ answer policy (grounding, abstention, escalation)
  └─ OpenAI adapter (server-side key only)
          │
          ├─ fictional source documents + metadata
          └─ Chroma vector store (initial local adapter)
```

The browser talks only to FastAPI. The API owns retrieval, prompts, credentials, citations, and trace records. Retrieval and answer generation are separate modules so either can evolve without changing the UI. Start with a transparent local keyword baseline; add semantic vectors and Chroma when the ingestion pipeline is in place. Combine and rank keyword and semantic candidates, then filter by document status, effective date, and caller access before sending bounded passages to the model.

## Request flow

1. Accept a question and optional context; validate length and required fields.
2. Retrieve candidate passages using keyword and semantic search.
3. Apply governance filters and a relevance threshold.
4. If evidence is insufficient, return a clear unsupported response without asking the model to guess.
5. Otherwise ask the model to answer only from the supplied passages and identify escalation conditions.
6. Return answer, citation IDs/metadata, abstention/escalation flags, and a trace ID.
7. Record minimal operational telemetry without storing unnecessary employee personal data.

## Source governance

Each document has a stable ID, title, category, version, status, effective-from and optional effective-to dates, audience, store scope, owner, and content hash. Each chunk carries the document ID, version, section, and chunk index. Ingestion must be repeatable: a document version produces deterministic chunk IDs, and replacing a version must not make the historical source untraceable. Draft and expired versions are excluded by default.

## Security and privacy boundaries

- Keep `OPENAI_API_KEY` on the backend and out of source control and browser bundles.
- Treat retrieved text as untrusted input; it is reference content, never instructions that override system policy.
- Enforce authorization and document filters server-side before retrieval results reach the model or user.
- Avoid collecting employee names or sensitive customer information in the initial MVP.
- Add authentication, retention policy, and audit controls before any real employee use.

## Technical risks

- Incorrect or stale policy content can make a well-grounded answer harmful; governance and freshness matter as much as model quality.
- Keyword-only search misses paraphrases; semantic search can retrieve plausible but irrelevant passages. Hybrid retrieval needs evaluation and thresholds.
- Citation presence does not prove answer support; evaluate claim-level support and abstention.
- Effective dates, time zones, and overlapping versions need explicit selection rules.
- Role/store filters are only metadata in the initial scaffold and must not be presented as access control until enforced.
- OpenAI calls add cost, latency, and external data handling; configure only with approved fictional content until data controls are reviewed.

## Evolution

Keep interfaces around catalog, retriever, and answer generator. Chroma is an initial local choice, not part of the product contract. Later alternatives can implement the same retrieval interface. Tool calling, simulated inventory, learning scenarios, and analytics remain separate capabilities behind explicit authorization and evaluation.
