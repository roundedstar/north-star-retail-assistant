from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.documents import load_documents
from backend.app.indexing import IndexReport, index_documents
from backend.app.knowledge_management import (
    KnowledgeManagementError,
    list_knowledge_documents,
    replace_document,
    set_document_active,
    upload_document,
)
from backend.app.retrieval import HybridRetriever, RelevanceConfig
from backend.app.vector_store import ChromaVectorStore


MODEL = "northstar-test-embedder"


class FakeEmbedder:
    model_name = MODEL

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 1.0] for text in texts]


def document_text(document_id: str, version: str, status: str, content: str) -> bytes:
    return (
        f"---\ndocument_id: {document_id}\ntitle: Test {document_id}\nversion: '{version}'\n"
        f"status: {status}\neffective_from: 2026-01-01\n---\n\n## Procedure\n{content}\n"
    ).encode()


def setup(tmp_path: Path):
    documents = tmp_path / "documents"
    documents.mkdir()
    index_dir = tmp_path / "chroma"

    def run_index(path: Path) -> IndexReport:
        return index_documents(path, index_dir, embedder=FakeEmbedder(), model_name=MODEL)

    def upload(filename: str, content: bytes):
        return upload_document(
            filename, content, documents_dir=documents, index_dir=index_dir, model_name=MODEL,
            indexer=run_index,
        )

    return documents, index_dir, run_index, upload


def test_list_existing_documents_and_index_summary(tmp_path: Path) -> None:
    documents, index_dir, run_index, _ = setup(tmp_path)
    (documents / "one.md").write_bytes(document_text("NS-ONE", "1.0", "approved", "Keep the queue marker by the register."))
    (documents / "two.md").write_bytes(document_text("NS-TWO", "2.0", "inactive", "Store spare hangers in the stockroom."))
    run_index(documents)

    library = list_knowledge_documents(documents, index_dir, MODEL)
    assert library["summary"] == {"total": 2, "active": 1, "inactive": 1}
    assert {doc["document_id"] for doc in library["documents"]} == {"NS-ONE", "NS-TWO"}
    assert all(doc["indexed"] for doc in library["documents"])
    assert {doc["status"] for doc in library["documents"]} == {"Active", "Inactive"}


def test_upload_indexes_document_and_prevents_duplicate_id_or_filename(tmp_path: Path) -> None:
    documents, _, _, upload = setup(tmp_path)
    result = upload("floor-guide.md", document_text("NS-GUIDE", "1.0", "approved", "Label the floor safety cones."))
    assert result["document"]["document_id"] == "NS-GUIDE"
    assert result["document"]["indexed"] is True
    assert result["indexing"]["embedded"] == 1
    with pytest.raises(KnowledgeManagementError) as duplicate_id:
        upload("other-name.md", document_text("NS-GUIDE", "2.0", "approved", "Different content."))
    assert duplicate_id.value.status_code == 409
    with pytest.raises(KnowledgeManagementError):
        upload("floor-guide.md", document_text("NS-OTHER", "1.0", "approved", "Different content."))
    assert (documents / "floor-guide.md").exists()
    assert not (documents / "other-name.md").exists()


def test_replacement_reindexes_new_version_and_removes_stale_content(tmp_path: Path) -> None:
    documents, index_dir, run_index, upload = setup(tmp_path)
    upload("guide.md", document_text("NS-GUIDE", "1.0", "approved", "Use the legacy amber marker for shelf checks."))
    result = replace_document(
        "NS-GUIDE", "1.0", "replacement.md",
        document_text("NS-GUIDE", "2.0", "inactive", "Use the updated violet label for shelf checks."),
        documents_dir=documents, index_dir=index_dir, model_name=MODEL, indexer=run_index,
    )
    assert result["document"]["version"] == "2.0"
    assert result["document"]["status"] == "Active"  # replacement preserves activation state
    assert result["document"]["indexed"] is True
    assert result["indexing"]["deleted"] == 1
    assert "updated violet" in load_documents(documents)[0].text
    assert len(load_documents(documents)) == 1

    store = ChromaVectorStore(index_dir, MODEL)
    retriever = HybridRetriever(
        load_documents(documents), FakeEmbedder(), store,
        RelevanceConfig(min_bm25_score=0, min_bm25_query_coverage=0.25, min_semantic_similarity=2),
    )
    new_result = retriever.search("Where is the updated violet label used?", mode="bm25")
    old_result = retriever.search("Where is the legacy amber marker used?", mode="bm25")
    assert new_result["matches"]
    assert not old_result["matches"]


def test_deactivation_removes_document_from_retrieval_and_reactivation_restores_it(tmp_path: Path) -> None:
    documents, index_dir, run_index, upload = setup(tmp_path)
    upload("guide.md", document_text("NS-GUIDE", "1.0", "approved", "Record the lilac transfer tag."))
    upload("other.md", document_text("NS-OTHER", "1.0", "approved", "Count the silver stock tray."))

    result = set_document_active(
        "NS-GUIDE", "1.0", False, documents_dir=documents, index_dir=index_dir,
        model_name=MODEL, indexer=run_index,
    )
    assert result["document"]["status"] == "Inactive"
    chunks = load_documents(documents)
    retriever = HybridRetriever(
        chunks, FakeEmbedder(), ChromaVectorStore(index_dir, MODEL),
        RelevanceConfig(min_bm25_score=0, min_bm25_query_coverage=0.25, min_semantic_similarity=2),
    )
    assert all(chunk.document_id != "NS-GUIDE" for chunk in retriever.chunks.values())
    deactivated_search = retriever.search("How do I record the lilac transfer tag?", mode="bm25")
    assert all(match["document_id"] != "NS-GUIDE" for match in deactivated_search["matches"])

    result = set_document_active(
        "NS-GUIDE", "1.0", True, documents_dir=documents, index_dir=index_dir,
        model_name=MODEL, indexer=run_index,
    )
    assert result["document"]["status"] == "Active"
    retriever = HybridRetriever(
        load_documents(documents), FakeEmbedder(), ChromaVectorStore(index_dir, MODEL),
        RelevanceConfig(min_bm25_score=0, min_bm25_query_coverage=0.25, min_semantic_similarity=2),
    )
    assert any(chunk.document_id == "NS-GUIDE" for chunk in retriever.chunks.values())
    activated_search = retriever.search("How do I record the lilac transfer tag?", mode="bm25")
    assert any(match["document_id"] == "NS-GUIDE" for match in activated_search["matches"])


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("../escape.md", document_text("NS-BAD", "1", "approved", "Some policy.")),
        ("guide.txt", document_text("NS-BAD", "1", "approved", "Some policy.")),
        ("broken.md", b"---\ndocument_id: [broken\n---\nText"),
        ("empty.md", b"  \n"),
        ("binary.md", b"\xff\x00"),
    ],
)
def test_invalid_upload_is_rejected_without_writing(tmp_path: Path, filename: str, content: bytes) -> None:
    documents, _, _, upload = setup(tmp_path)
    with pytest.raises(KnowledgeManagementError):
        upload(filename, content)
    assert list(documents.rglob("*.md")) == []


def test_indexing_failure_restores_previous_file_or_removes_new_upload(tmp_path: Path) -> None:
    documents, index_dir, run_index, upload = setup(tmp_path)
    initial = document_text("NS-GUIDE", "1.0", "approved", "Keep the original blue marker." )
    upload("guide.md", initial)
    refreshed = []

    def failing_index(path: Path) -> IndexReport:
        raise RuntimeError("embedding unavailable")

    with pytest.raises(KnowledgeManagementError) as failed_replace:
        replace_document(
            "NS-GUIDE", "1.0", "guide-new.md",
            document_text("NS-GUIDE", "2.0", "approved", "Use the new orange marker."),
            documents_dir=documents, index_dir=index_dir, model_name=MODEL,
            indexer=failing_index, refresh_runtime=lambda: refreshed.append(True),
        )
    assert failed_replace.value.status_code == 503
    assert (documents / "guide.md").read_bytes() == initial
    assert refreshed

    with pytest.raises(KnowledgeManagementError) as failed_upload:
        upload_document(
            "new.md", document_text("NS-NEW", "1.0", "approved", "A new instruction."),
            documents_dir=documents, index_dir=index_dir, model_name=MODEL, indexer=failing_index,
        )
    assert failed_upload.value.status_code == 503
    assert not (documents / "new.md").exists()
