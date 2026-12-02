"""BM25 + dense semantic retrieval with reciprocal-rank fusion."""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, Protocol

from rank_bm25 import BM25Plus

from .documents import KnowledgeChunk


SearchMode = Literal["bm25", "semantic", "hybrid"]
STOP_WORDS = {
    "what", "when", "where", "which", "who", "how", "should", "could", "would",
    "can", "does", "did", "the", "and", "for", "with", "from", "into", "that",
    "this", "have", "has", "are", "was", "were", "you", "your", "our", "their",
    "about", "want", "wants", "item", "store", "northstar", "there", "they", "them",
}


def tokenize(text: str) -> list[str]:
    return [
        word for word in re.findall(r"[a-z0-9]+", text.lower())
        if len(word) > 2 and word not in STOP_WORDS
    ]


def _date_or_none(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def is_active(chunk: KnowledgeChunk | dict[str, Any], on_date: date | None = None) -> bool:
    """Only approved, currently effective source material is eligible for search."""
    on_date = on_date or date.today()
    get = chunk.get if isinstance(chunk, dict) else lambda key, default=None: getattr(chunk, key, default)
    if str(get("status", "")).lower() != "approved":
        return False
    effective_from = _date_or_none(get("effective_from", ""))
    effective_to = _date_or_none(get("effective_to", ""))
    if effective_from and effective_from > on_date:
        return False
    if effective_to and effective_to < on_date:
        return False
    return True


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class SemanticStore(Protocol):
    def search(self, vector: list[float], limit: int) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class RelevanceConfig:
    min_bm25_score: float = 0.7
    min_bm25_query_coverage: float = 0.25
    min_semantic_similarity: float = 0.60
    rrf_k: int = 60
    candidate_limit: int = 10

    @classmethod
    def from_env(cls) -> "RelevanceConfig":
        return cls(
            min_bm25_score=float(os.getenv("NORTHSTAR_MIN_BM25_SCORE", "0.7")),
            min_bm25_query_coverage=float(os.getenv("NORTHSTAR_MIN_BM25_QUERY_COVERAGE", "0.25")),
            min_semantic_similarity=float(os.getenv("NORTHSTAR_MIN_SEMANTIC_SIMILARITY", "0.60")),
            rrf_k=int(os.getenv("NORTHSTAR_RRF_K", "60")),
            candidate_limit=int(os.getenv("NORTHSTAR_CANDIDATE_LIMIT", "10")),
        )


@dataclass(frozen=True)
class RelevanceAssessment:
    passed: bool
    reason: str
    bm25_supported: bool
    semantic_supported: bool


def assess_relevance(
    result: dict[str, Any],
    config: RelevanceConfig,
) -> RelevanceAssessment:
    bm25_supported = (
        result.get("bm25_score") is not None
        and result["bm25_score"] >= config.min_bm25_score
        and result.get("bm25_query_coverage", 0.0) >= config.min_bm25_query_coverage
    )
    semantic_supported = (
        result.get("semantic_similarity") is not None
        and result["semantic_similarity"] >= config.min_semantic_similarity
    )
    passed = bm25_supported or semantic_supported
    if bm25_supported and semantic_supported:
        reason = "bm25_and_semantic_thresholds_met"
    elif bm25_supported:
        reason = "bm25_thresholds_met"
    elif semantic_supported:
        reason = "semantic_threshold_met"
    else:
        reason = "no_retrieval_signal_met_threshold"
    return RelevanceAssessment(passed, reason, bm25_supported, semantic_supported)


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    k: int = 60,
) -> list[dict[str, Any]]:
    """Fuse ranked candidates without comparing incompatible raw score scales."""
    fused: dict[str, dict[str, Any]] = {}
    for ranked_list in ranked_lists:
        for rank, result in enumerate(ranked_list, start=1):
            chunk_id = result["chunk_id"]
            entry = fused.setdefault(chunk_id, dict(result))
            entry["rrf_score"] = entry.get("rrf_score", 0.0) + 1.0 / (k + rank)
            for field in ("bm25_score", "bm25_query_coverage", "semantic_similarity"):
                if result.get(field) is not None:
                    entry[field] = result[field]
    return sorted(fused.values(), key=lambda item: (-item["rrf_score"], item["chunk_id"]))


class HybridRetriever:
    def __init__(
        self,
        chunks: list[KnowledgeChunk],
        embedder: Embedder,
        semantic_store: SemanticStore,
        config: RelevanceConfig | None = None,
    ) -> None:
        self.chunks = {chunk.chunk_id: chunk for chunk in chunks if is_active(chunk)}
        if not self.chunks:
            raise ValueError("No approved, currently effective Markdown chunks are available for search.")
        self.embedder = embedder
        self.semantic_store = semantic_store
        self.config = config or RelevanceConfig.from_env()
        ordered = list(self.chunks.values())
        self._tokens = [tokenize(chunk.text) for chunk in ordered]
        # BM25Plus maintains positive term contributions even for very small corpora,
        # which avoids BM25Okapi's negative average-IDF corner case on six short SOPs.
        self._bm25 = BM25Plus(self._tokens)
        self._ordered_chunks = ordered

    def _bm25_search(self, query: str, limit: int) -> list[dict[str, Any]]:
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        scores = self._bm25.get_scores(query_tokens)
        query_set = set(query_tokens)
        ranked = []
        for index, score in enumerate(scores):
            chunk = self._ordered_chunks[index]
            if score <= 0:
                continue
            coverage = len(query_set & set(self._tokens[index])) / len(query_set)
            ranked.append({
                **chunk.as_metadata(),
                "chunk_id": chunk.chunk_id,
                "text": chunk.text,
                "excerpt": chunk.text,
                "bm25_score": float(score),
                "bm25_query_coverage": coverage,
                "semantic_similarity": None,
            })
        return sorted(ranked, key=lambda item: (-item["bm25_score"], item["chunk_id"]))[:limit]

    def _semantic_search(self, query: str, limit: int) -> list[dict[str, Any]]:
        vectors = self.embedder.embed([query])
        if len(vectors) != 1:
            raise RuntimeError("Embedding provider must return exactly one query vector.")
        results = []
        for hit in self.semantic_store.search(vectors[0], limit):
            chunk_id = hit["chunk_id"]
            chunk = self.chunks.get(chunk_id)
            if chunk is None:
                continue
            results.append({
                **chunk.as_metadata(),
                "chunk_id": chunk_id,
                "text": chunk.text,
                "excerpt": chunk.text,
                "bm25_score": None,
                "bm25_query_coverage": None,
                "semantic_similarity": float(hit["similarity"]),
            })
        return results

    def search(self, query: str, limit: int = 5, mode: SearchMode = "hybrid") -> dict[str, Any]:
        if not query.strip():
            return {"matches": [], "abstained": True, "relevance": {"passed": False, "reason": "empty_query"}}
        candidate_limit = max(limit, self.config.candidate_limit)
        bm25_results = self._bm25_search(query, candidate_limit) if mode in ("bm25", "hybrid") else []
        semantic_results = self._semantic_search(query, candidate_limit) if mode in ("semantic", "hybrid") else []

        if mode == "bm25":
            candidates = bm25_results
        elif mode == "semantic":
            candidates = semantic_results
        else:
            candidates = reciprocal_rank_fusion([bm25_results, semantic_results], k=self.config.rrf_k)

        relevant = []
        assessments = []
        for candidate in candidates:
            assessment = assess_relevance(candidate, self.config)
            assessments.append(assessment)
            if assessment.passed:
                relevant.append(candidate)
        matches = relevant[:limit]
        passed = bool(matches)
        reason = (
            "at_least_one_candidate_met_relevance_threshold"
            if passed else "no_retrieval_signal_met_threshold"
        )
        return {
            "matches": matches,
            "abstained": not passed,
            "relevance": {
                "passed": passed,
                "reason": reason,
                "bm25_supported_candidates": sum(a.bm25_supported for a in assessments),
                "semantic_supported_candidates": sum(a.semantic_supported for a in assessments),
            },
        }
