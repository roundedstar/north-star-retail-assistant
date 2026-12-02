from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from backend.app.documents import KnowledgeChunk, load_documents, load_markdown
from backend.app.evaluate import evaluate_cases
from backend.app.indexing import index_documents
from backend.app.main import QuestionRequest, answer_question
from backend.app.retrieval import (
    HybridRetriever,
    RelevanceConfig,
    assess_relevance,
    is_active,
    reciprocal_rank_fusion,
)
from backend.app.vector_store import ChromaVectorStore


ROOT = Path(__file__).resolve().parents[2]


class FakeEmbedder:
    model_name = "fake-v1"

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [[float(len(text)), 1.0] for text in texts]


class FakeStore:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, Any]] = {}
        self.deleted: list[str] = []

    def get_records(self) -> list[dict[str, Any]]:
        return list(self.records.values())

    def upsert(self, chunks, vectors, model_name) -> None:
        for chunk, vector in zip(chunks, vectors, strict=True):
            self.records[chunk.chunk_id] = {
                "chunk_id": chunk.chunk_id,
                "text": chunk.text,
                "metadata": {**chunk.as_metadata(model_name), "vector": vector},
            }

    def delete(self, chunk_ids: list[str]) -> None:
        self.deleted.extend(chunk_ids)
        for chunk_id in chunk_ids:
            self.records.pop(chunk_id, None)

    def search(self, vector: list[float], limit: int) -> list[dict[str, Any]]:
        return []


def make_chunk(
    text: str = "Place damaged stock in the designated area and notify the Store Manager.",
    status: str = "approved",
    effective_from: str = "2026-01-01",
    effective_to: str = "",
) -> KnowledgeChunk:
    return KnowledgeChunk(
        chunk_id="stable-chunk-1", document_id="NS-SOP-002", title="Damaged Stock Handling SOP",
        section="Review and disposition", version="1.0", effective_from=effective_from,
        effective_to=effective_to, status=status, category="inventory", audience="all_store_team",
        store_scope="all_stores", source_path="damaged-stock.md", content_hash="abc123",
        text=text, chunk_index=1,
    )


def test_markdown_chunking_preserves_metadata_and_groups_paragraphs(tmp_path: Path) -> None:
    docs = tmp_path / "documents"
    docs.mkdir()
    path = docs / "policy.md"
    path.write_text(
        "---\ndocument_id: NS-TEST-1\ntitle: Test Policy\nversion: '2.0'\n"
        "status: approved\neffective_from: 2026-01-01\neffective_to: null\n---\n"
        "# Test Policy\n\n## Returns\nAsk for proof of purchase. Inspect the item and tags.\n\n"
        "If the purchase cannot be verified, ask a manager to review.\n\n"
        "## Damaged stock\nIsolate the item from sale.\n",
        encoding="utf-8",
    )
    chunks = load_markdown(path, docs)
    assert len(chunks) == 2
    returns = chunks[0]
    assert returns.title == "Test Policy"
    assert returns.document_id == "NS-TEST-1"
    assert returns.section == "Returns"
    assert returns.version == "2.0"
    assert returns.effective_from == "2026-01-01"
    assert len(returns.content_hash) == 64
    assert "manager to review" in returns.text
    assert load_markdown(path, docs)[0].chunk_id == returns.chunk_id


def test_markdown_nested_headings_and_long_sections(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    path = docs / "long.md"
    path.write_text(
        "---\ndocument_id: NS-LONG\ntitle: Long Guide\nversion: 1\n---\n"
        "# Long Guide\n## Transfers\n### Receiving\n"
        + ("Check each item against the transfer record before confirming receipt. " * 12)
        + "\n\n## Dispatch\nPack securely and record dispatch.\n",
        encoding="utf-8",
    )
    chunks = load_markdown(path, docs, max_chars=200)
    assert chunks[0].section == "Transfers › Receiving"
    assert "Transfers › Receiving" in chunks[0].text or "Check each item" in chunks[0].text
    assert all(len(chunk.text) <= 200 for chunk in chunks)
    assert any(chunk.section == "Dispatch" for chunk in chunks)


def test_active_status_and_effective_dates() -> None:
    assert is_active(make_chunk(), on_date=__import__("datetime").date(2026, 11, 17))
    assert not is_active(make_chunk(status="superseded"))
    assert not is_active(make_chunk(effective_from="2027-01-01"), on_date=__import__("datetime").date(2026, 11, 17))
    assert not is_active(make_chunk(effective_to="2026-11-16"), on_date=__import__("datetime").date(2026, 11, 17))


def test_rrf_combines_ranks_and_deduplicates_chunks() -> None:
    bm25 = [
        {"chunk_id": "shared", "document_id": "A", "bm25_score": 4.0},
        {"chunk_id": "lexical-only", "document_id": "B", "bm25_score": 2.0},
    ]
    semantic = [
        {"chunk_id": "shared", "document_id": "A", "semantic_similarity": 0.8},
        {"chunk_id": "semantic-only", "document_id": "C", "semantic_similarity": 0.7},
    ]
    fused = reciprocal_rank_fusion([bm25, semantic], k=60)
    assert [item["chunk_id"] for item in fused][0] == "shared"
    assert len(fused) == 3
    assert fused[0]["bm25_score"] == 4.0
    assert fused[0]["semantic_similarity"] == 0.8


def test_relevance_thresholds_are_configurable_and_require_signal() -> None:
    result = {"bm25_score": 1.2, "bm25_query_coverage": 0.5, "semantic_similarity": 0.3}
    strict = RelevanceConfig(min_bm25_score=2.0, min_bm25_query_coverage=0.4, min_semantic_similarity=0.7)
    relaxed = replace(strict, min_bm25_score=1.0)
    assert not assess_relevance(result, strict).passed
    assert assess_relevance(result, relaxed).passed


def test_bm25_search_returns_cited_active_chunk() -> None:
    chunk = make_chunk()
    retriever = HybridRetriever(
        [chunk], FakeEmbedder(), FakeStore(),
        RelevanceConfig(min_bm25_score=0.0, min_bm25_query_coverage=0.25, min_semantic_similarity=2.0),
    )
    result = retriever.search("What should I do with damaged stock?", mode="bm25")
    assert not result["abstained"]
    assert result["matches"][0]["chunk_id"] == chunk.chunk_id
    assert result["matches"][0]["document_id"] == chunk.document_id


def test_indexing_is_idempotent_and_removes_changed_chunks(tmp_path: Path) -> None:
    docs = tmp_path / "documents"
    docs.mkdir()
    source = docs / "guide.md"
    source.write_text(
        "---\ndocument_id: NS-TEST\ntitle: Test Guide\nversion: '1'\nstatus: approved\n---\n"
        "## Handling\nKeep the stock isolated until the manager records the next step.\n",
        encoding="utf-8",
    )
    store, embedder = FakeStore(), FakeEmbedder()
    first = index_documents(docs, tmp_path / "index", embedder=embedder, store=store)
    assert first.embedded == 1 and first.deleted == 0
    calls_after_first = embedder.calls
    second = index_documents(docs, tmp_path / "index", embedder=embedder, store=store)
    assert second.unchanged == 1 and embedder.calls == calls_after_first

    source.write_text(source.read_text(encoding="utf-8").replace("Keep the stock isolated", "Keep the item isolated"), encoding="utf-8")
    third = index_documents(docs, tmp_path / "index", embedder=embedder, store=store)
    assert third.embedded == 1 and third.deleted == 1
    assert len(store.records) == 1


def test_failed_embedding_keeps_previous_index_records(tmp_path: Path) -> None:
    docs = tmp_path / "documents"
    docs.mkdir()
    source = docs / "guide.md"
    source.write_text(
        "---\ndocument_id: NS-TEST\ntitle: Test Guide\nversion: '1'\nstatus: approved\n---\n"
        "## Handling\nKeep the stock isolated until the manager records the next step.\n",
        encoding="utf-8",
    )
    store, embedder = FakeStore(), FakeEmbedder()
    index_documents(docs, tmp_path / "index", embedder=embedder, store=store)
    previous_ids = set(store.records)
    source.write_text(source.read_text(encoding="utf-8").replace("Keep the stock isolated", "Keep the item isolated"), encoding="utf-8")

    class FailingEmbedder(FakeEmbedder):
        def embed(self, texts: list[str]) -> list[list[float]]:
            raise RuntimeError("model unavailable")

    try:
        index_documents(docs, tmp_path / "index", embedder=FailingEmbedder(), store=store)
    except RuntimeError as error:
        assert "model unavailable" in str(error)
    else:
        raise AssertionError("Expected embedding failure")
    assert set(store.records) == previous_ids


def test_chroma_uses_separate_local_collections_per_embedding_model(tmp_path: Path) -> None:
    first = ChromaVectorStore(tmp_path / "chroma", "model-a")
    second = ChromaVectorStore(tmp_path / "chroma", "model-b")
    assert first._collection.name != second._collection.name


def test_api_answer_abstains_without_citations() -> None:
    class AbstainingRetriever:
        def search(self, question, limit, mode):
            return {"matches": [], "abstained": True, "relevance": {"passed": False, "reason": "below_threshold"}}

    response = answer_question(QuestionRequest(question="What is the parental leave policy?"), AbstainingRetriever())
    assert response["abstained"] is True
    assert response["citations"] == []


def test_current_documents_have_stable_unique_chunks() -> None:
    chunks = load_documents(ROOT / "data" / "documents")
    assert len(chunks) >= 6
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert {chunk.document_id for chunk in chunks} == {
        "NS-POL-001", "NS-SOP-002", "NS-SOP-003", "NS-SOP-004", "NS-SOP-005", "NS-POL-006"
    }


def test_evaluation_reports_source_recall_and_abstention_failures() -> None:
    class EvalRetriever:
        def search(self, question, limit, mode):
            if question == "answerable":
                matches = [{"document_id": "NS-POL-001"}]
                return {"matches": matches, "abstained": False}
            return {"matches": [{"document_id": "NS-SOP-005"}], "abstained": False}

    cases = [
        {"case_id": "A", "question": "answerable", "expected_answerable": True, "expected_document_ids": ["NS-POL-001"]},
        {"case_id": "U", "question": "unsupported", "expected_answerable": False, "expected_document_ids": []},
    ]
    report = evaluate_cases(EvalRetriever(), cases)
    assert report["hybrid"]["hit_rate_at_5"] == 1.0
    assert report["hybrid"]["mrr"] == 1.0
    assert report["hybrid"]["source_precision"] == 1.0
    assert report["hybrid"]["unsupported_false_positive_case_ids"] == ["U"]
    assert report["hybrid"]["abstention_recall"] == 0.0
