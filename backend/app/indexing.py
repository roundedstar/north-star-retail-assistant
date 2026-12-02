"""Reproducible, idempotent indexing for Markdown knowledge documents."""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .documents import KnowledgeChunk, load_documents
from .embeddings import DEFAULT_MODEL, FastEmbedder
from .vector_store import ChromaVectorStore


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DOCUMENTS_DIR = ROOT / "data" / "documents"
DEFAULT_INDEX_DIR = ROOT / ".local" / "chroma"


class Embedder(Protocol):
    model_name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class VectorStore(Protocol):
    def get_records(self) -> list[dict[str, Any]]: ...
    def upsert(self, chunks: list[KnowledgeChunk], vectors: list[list[float]], model_name: str) -> None: ...
    def delete(self, chunk_ids: list[str]) -> None: ...


@dataclass(frozen=True)
class IndexReport:
    documents: int
    chunks: int
    embedded: int
    unchanged: int
    deleted: int
    model: str


def index_documents(
    documents_dir: Path = DEFAULT_DOCUMENTS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    *,
    embedder: Embedder | None = None,
    store: VectorStore | None = None,
    model_name: str = DEFAULT_MODEL,
) -> IndexReport:
    chunks = load_documents(documents_dir)
    if len({chunk.chunk_id for chunk in chunks}) != len(chunks):
        raise ValueError("Duplicate stable chunk IDs were generated; check document IDs and content.")

    embedder = embedder or FastEmbedder(model_name)
    model_name = getattr(embedder, "model_name", model_name)
    store = store or ChromaVectorStore(index_dir, model_name)
    existing = {record["chunk_id"]: record for record in store.get_records()}
    target_ids = {chunk.chunk_id for chunk in chunks}
    stale_ids = sorted(set(existing) - target_ids)

    to_embed: list[KnowledgeChunk] = []
    unchanged = 0
    for chunk in chunks:
        prior = existing.get(chunk.chunk_id)
        prior_metadata = (prior or {}).get("metadata", {})
        is_current = (
            prior is not None
            and prior_metadata.get("content_hash") == chunk.content_hash
            and prior_metadata.get("embedding_model") == model_name
            and prior.get("text") == chunk.text
        )
        if is_current:
            unchanged += 1
        else:
            to_embed.append(chunk)

    if to_embed:
        vectors = embedder.embed([chunk.text for chunk in to_embed])
        if len(vectors) != len(to_embed):
            raise RuntimeError("Embedding provider returned a different number of vectors than input chunks.")
        store.upsert(to_embed, vectors, model_name)
    # Keep old records available until replacement embeddings have been generated
    # and upserted successfully.
    store.delete(stale_ids)
    return IndexReport(
        documents=len({(chunk.document_id, chunk.version) for chunk in chunks}),
        chunks=len(chunks),
        embedded=len(to_embed),
        unchanged=unchanged,
        deleted=len(stale_ids),
        model=model_name,
    )


def _main() -> None:
    parser = argparse.ArgumentParser(description="Build or refresh the local North Star knowledge index.")
    parser.add_argument("--documents", type=Path, default=DEFAULT_DOCUMENTS_DIR)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--model", default=os.getenv("NORTHSTAR_EMBEDDING_MODEL", DEFAULT_MODEL))
    args = parser.parse_args()
    report = index_documents(args.documents, args.index, model_name=args.model)
    print(
        f"Indexed {report.documents} documents / {report.chunks} chunks with {report.model}: "
        f"embedded {report.embedded}, unchanged {report.unchanged}, deleted {report.deleted}."
    )


if __name__ == "__main__":
    _main()
