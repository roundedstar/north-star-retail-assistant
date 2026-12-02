# North Star assistant architecture

## Question and answer flow

```text
Store associate question
          │
          ▼
FastAPI question endpoint
          │
          ├─ BM25 (rank-bm25, in memory from active Markdown chunks)
          └─ FastEmbed query vector → Chroma PersistentClient (local)
                         │
                         ▼
                  Reciprocal Rank Fusion
                         │
                         ▼
              Relevance gate
                         │
                         ▼
             Gemini structured generation
                         │
                         ▼
           citation ID validation and metadata
              from retrieved chunks only
```

The configurable relevance gate runs before generation. Retrieval abstention skips the Gemini call. After generation, the API validates every cited chunk ID against the retrieved results and builds citation metadata from those results. Generation can separately abstain when retrieved passages do not answer the specific question.

## Document loading and chunking

Markdown files use YAML frontmatter for document ID, title, category, version, status, effective dates, audience, and store scope. The loader splits on Markdown headings and packs complete paragraphs into bounded chunks. It only splits an oversized paragraph at sentence boundaries when possible. Chunk records retain the source title, document ID, section path, version, effective dates, status, source path, full-document SHA-256 content hash, and a deterministic chunk ID.

The chunk ID hashes the stable document ID, version, section heading, and passage text. A re-run with unchanged content produces the same IDs. Indexing compares existing metadata and only re-embeds chunks whose source content or embedding model changed. It removes chunks no longer present in the source tree. Superseded and future-effective chunks remain stored with their metadata but are excluded from active retrieval.

The CLI and HQ management API run the same idempotent indexing function after document changes. After a successful update, the API clears the cached BM25/runtime state with `refresh_search_runtime()`. Replacing a document updates its existing source file and removes stale chunks during index synchronization; this demo does not retain a version history.

## Search and ranking

BM25 ranks lexical matches over active chunk text. FastEmbed creates dense vectors locally; Chroma stores vectors, text, and metadata in `.local/chroma`. The collection uses cosine distance. At query time, both retrievers return a candidate list. RRF combines candidates by chunk ID using `sum(1 / (k + rank))`, with one-based ranks and a configurable `k` (default 60). It avoids comparing raw BM25 scores directly with cosine similarity.

The relevance gate evaluates per-candidate evidence: BM25 score plus unique query-term coverage, or cosine similarity. Defaults are configurable with `NORTHSTAR_MIN_BM25_SCORE`, `NORTHSTAR_MIN_BM25_QUERY_COVERAGE`, `NORTHSTAR_MIN_SEMANTIC_SIMILARITY`, `NORTHSTAR_RRF_K`, and `NORTHSTAR_CANDIDATE_LIMIT`. The initial semantic threshold is 0.60, a starting value for the small demo dataset rather than a validated cutoff. If no candidate clears its channel's configured thresholds, the API abstains and returns no citations. Review threshold changes against evaluation cases. An embedding similarity or RRF score is not a probability of correctness.

## Index lifecycle and local storage

- Build/update the local index with `python -m backend.app.indexing`.
- Chroma artifacts live under `.local/chroma/`, excluded from Git.
- FastEmbed downloads its selected model on first use to its local cache; model files are not copied into the repository.
- Set `NORTHSTAR_EMBEDDING_MODEL` consistently before indexing and running the API. Index metadata records the model name; runtime rejects a stale index after document or model changes.
- The index is local and intended for the MVP. A future multi-worker or shared deployment should move to a server-backed vector store behind the `ChromaVectorStore` adapter boundary.

## Citation and governance data

Each result retains a stable `chunk_id`, `document_id`, title, section heading, version, effective date, status, source path, and content hash. Only `approved` documents whose effective period includes today's date are eligible. The current endpoint has no user authentication, so audience and store scope are retained as metadata but are not access control. Enforce them server-side before using non-fictional or restricted content.

## Evaluation

`data/evaluation/questions.json` contains fictional answerable and unanswerable store-associate questions. The runner compares BM25-only, semantic-only, and hybrid retrieval using Hit Rate@5, MRR, source precision, abstention precision/recall, and answerable abstention rate. These retrieval metrics do not assess generated answer quality, grounding, or citation entailment; those require a separately reviewed answer evaluation set.

## Deliberate boundaries

- Embedding and retrieval run locally; Gemini is used only for answer generation.
- The local Knowledge Management portal supports Markdown upload, replacement, and activation changes. It has no authentication and is intended only for a local demo; do not expose its backend routes to a public network as-is.
- No BI, sales analytics, or operational reporting is included.
- No hosted database or background worker is required for the local MVP.
