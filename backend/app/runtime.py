"""Composition root for the persistent local retrieval runtime."""

from __future__ import annotations

import os
from pathlib import Path

from .documents import load_documents
from .embeddings import DEFAULT_MODEL, FastEmbedder
from .indexing import DEFAULT_DOCUMENTS_DIR, DEFAULT_INDEX_DIR
from .retrieval import HybridRetriever, RelevanceConfig
from .vector_store import ChromaVectorStore


def create_retriever(
    documents_dir: Path = DEFAULT_DOCUMENTS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
) -> HybridRetriever:
    chunks = load_documents(documents_dir)
    embedder = FastEmbedder(model_name or os.getenv("NORTHSTAR_EMBEDDING_MODEL", DEFAULT_MODEL))
    store = ChromaVectorStore(index_dir, embedder.model_name)
    if store.count() == 0:
        raise RuntimeError("The local knowledge index is empty. Run `python -m backend.app.indexing` first.")
    indexed = {record["chunk_id"]: record for record in store.get_records()}
    expected_ids = {chunk.chunk_id for chunk in chunks}
    if expected_ids != set(indexed):
        raise RuntimeError("The local knowledge index is out of date. Run `python -m backend.app.indexing` first.")
    for chunk in chunks:
        metadata = indexed[chunk.chunk_id]["metadata"]
        if metadata.get("content_hash") != chunk.content_hash or metadata.get("embedding_model") != embedder.model_name:
            raise RuntimeError("Documents or embedding model changed. Rebuild the index with `python -m backend.app.indexing`.")
    return HybridRetriever(chunks, embedder, store, RelevanceConfig.from_env())
