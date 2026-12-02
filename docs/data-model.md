# Initial data model

| Entity | Important fields | Purpose |
|---|---|---|
| Document | `document_id`, `title`, `category`, `version`, `status`, `effective_from`, `effective_to`, `audience`, `store_scope`, `owner`, `content_hash` | Governance and source identity |
| Chunk | `chunk_id`, `document_id`, `version`, `section`, `chunk_index`, `text` | Retrieval unit with a stable source link |
| Query | `trace_id`, `question`, `created_at`, optional `role` and `store_id` | Minimal request trace; avoid employee identity initially |
| Retrieval result | `trace_id`, `chunk_id`, `rank`, `keyword_score`, `semantic_score`, `final_score` | Explainable candidate selection |
| Answer | `trace_id`, `answer_text`, `abstained`, `escalation_required`, `model_id`, `prompt_version` | Reproducibility and quality review |
| Citation | `trace_id`, `chunk_id`, `document_id`, `version`, `section` | Exact evidence shown to the employee |
| Evaluation case | `case_id`, `question`, `expected_answerable`, `expected_document_ids`, `expected_escalation`, `review_notes` | Repeatable retrieval and answer quality checks |

Access scope is represented as `audience` and `store_scope` on documents and an optional caller role/store context on requests. The server must enforce the intersection before retrieval; metadata alone is not enforcement. The MVP may omit employee accounts, but must not imply that role restrictions are active until authentication and filtering are implemented.
