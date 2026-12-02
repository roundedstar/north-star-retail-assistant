# North Star search data model

| Entity | Fields | Search/lifecycle use |
|---|---|---|
| Document source | `document_id`, `title`, `category`, `version`, `status`, `effective_from`, `effective_to`, `audience`, `store_scope`, `source_path`, `content_hash` | Frontmatter and source identity; retained for citation and future upload governance |
| Search chunk | `chunk_id`, document fields, `section`, `chunk_index`, `text` | BM25 unit and Chroma record; stable per document version, section, and passage |
| Chroma record | chunk ID, vector, text, scalar metadata including `embedding_model` | Local semantic search and update comparison |
| Retrieval result | `chunk_id`, `bm25_score`, `bm25_query_coverage`, `semantic_similarity`, `rrf_score`, source metadata | Explainable rank fusion and configurable relevance checks |
| Evaluation case | `case_id`, `question`, `expected_answerable`, `expected_document_ids`, `expected_escalation`, `review_notes` | Offline retrieval comparison and abstention measurement |

Chroma stores passages and metadata in `.local/chroma`. BM25 is built in memory from the same active chunks whenever the API process initializes its retriever. The content hash is SHA-256 over the full Markdown source. The chunk ID is a SHA-256 digest over document ID, version, section path, and passage-text digest.

Indexing is a deterministic sync of the Markdown source tree. Unchanged records are skipped; changed passages are re-embedded and upserted; records not present in the source tree are removed. Older versions can coexist when they are retained as separate Markdown source files with distinct versions. `status` and effective dates determine whether records are searchable; `audience` and `store_scope` are currently metadata only because authentication and authorization are not implemented.
