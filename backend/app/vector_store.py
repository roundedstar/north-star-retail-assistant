"""Chroma adapter for local persistent semantic search."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .documents import KnowledgeChunk


COLLECTION_NAME = "northstar_knowledge_chunks"


class ChromaVectorStore:
    def __init__(self, path: Path, model_name: str) -> None:
        import chromadb

        self._client = chromadb.PersistentClient(path=str(path))
        collection_name = f"{COLLECTION_NAME}_{hashlib.sha256(model_name.encode('utf-8')).hexdigest()[:10]}"
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={
                "hnsw:space": "cosine",
                "description": "North Star approved knowledge chunks",
                "embedding_model": model_name,
            },
        )

    def count(self) -> int:
        return self._collection.count()

    def get_records(self) -> list[dict[str, Any]]:
        result = self._collection.get(include=["documents", "metadatas"])
        return [
            {"chunk_id": chunk_id, "text": text, "metadata": metadata or {}}
            for chunk_id, text, metadata in zip(
                result.get("ids", []), result.get("documents", []), result.get("metadatas", []), strict=False
            )
        ]

    def upsert(self, chunks: list[KnowledgeChunk], vectors: list[list[float]], model_name: str) -> None:
        if not chunks:
            return
        self._collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=[chunk.text for chunk in chunks],
            embeddings=vectors,
            metadatas=[chunk.as_metadata(model_name) for chunk in chunks],
        )

    def delete(self, chunk_ids: list[str]) -> None:
        if chunk_ids:
            self._collection.delete(ids=chunk_ids)

    def search(self, vector: list[float], limit: int) -> list[dict[str, Any]]:
        if not self.count():
            return []
        result = self._collection.query(
            query_embeddings=[vector],
            n_results=min(limit, self.count()),
            where={"status": "approved"},
            include=["documents", "metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        texts = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        return [
            {
                "chunk_id": chunk_id,
                "text": text,
                "metadata": metadata or {},
                "distance": float(distance),
                "similarity": 1.0 - float(distance),
            }
            for chunk_id, text, metadata, distance in zip(ids, texts, metadatas, distances, strict=False)
        ]
