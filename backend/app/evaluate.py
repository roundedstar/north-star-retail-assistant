"""Evaluate retrieval variants against expected source documents."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .indexing import DEFAULT_DOCUMENTS_DIR, DEFAULT_INDEX_DIR
from .runtime import create_retriever


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVALUATION = ROOT / "data" / "evaluation" / "questions.json"
MODES = ("bm25", "semantic", "hybrid")


def evaluate_cases(retriever: Any, cases: list[dict[str, Any]], top_k: int = 5) -> dict[str, dict[str, Any]]:
    reports: dict[str, dict[str, Any]] = {}
    for mode in MODES:
        answerable = 0
        hits = 0
        reciprocal_ranks: list[float] = []
        relevant_sources = 0
        returned_sources = 0
        true_abstentions = 0
        predicted_abstentions = 0
        unsupported_cases = 0
        unsupported_correct = 0
        answerable_abstentions = 0
        answerable_misses: list[str] = []
        unsupported_false_positives: list[str] = []

        for case in cases:
            expected = set(case.get("expected_document_ids", []))
            is_answerable = bool(case.get("expected_answerable", bool(expected)))
            result = retriever.search(case["question"], limit=top_k, mode=mode)
            matches = result["matches"]
            predicted_abstention = bool(result["abstained"])
            predicted_abstentions += int(predicted_abstention)
            if is_answerable:
                answerable += 1
                answerable_abstentions += int(predicted_abstention)
                docs = [match["document_id"] for match in matches]
                unique_docs = set(docs)
                correct_docs = expected & unique_docs
                relevant_sources += len(correct_docs)
                returned_sources += len(unique_docs)
                if correct_docs:
                    hits += 1
                else:
                    answerable_misses.append(case["case_id"])
                reciprocal_rank = 0.0
                for rank, doc_id in enumerate(docs, start=1):
                    if doc_id in expected:
                        reciprocal_rank = 1.0 / rank
                        break
                reciprocal_ranks.append(reciprocal_rank)
            else:
                unsupported_cases += 1
                if predicted_abstention:
                    true_abstentions += 1
                    unsupported_correct += 1
                else:
                    unsupported_false_positives.append(case["case_id"])

        reports[mode] = {
            "hit_rate_k": top_k,
            "answerable_cases": answerable,
            "unsupported_cases": unsupported_cases,
            f"hit_rate_at_{top_k}": hits / answerable if answerable else 0.0,
            "mrr": sum(reciprocal_ranks) / answerable if answerable else 0.0,
            "source_precision": relevant_sources / returned_sources if returned_sources else 0.0,
            "abstention_precision": true_abstentions / predicted_abstentions if predicted_abstentions else 0.0,
            "abstention_recall": unsupported_correct / unsupported_cases if unsupported_cases else 0.0,
            "answerable_abstention_rate": answerable_abstentions / answerable if answerable else 0.0,
            "answerable_miss_case_ids": answerable_misses,
            "unsupported_false_positive_case_ids": unsupported_false_positives,
        }
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare North Star BM25, semantic, and hybrid retrieval.")
    parser.add_argument("--documents", type=Path, default=DEFAULT_DOCUMENTS_DIR)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_EVALUATION)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    cases = json.loads(args.dataset.read_text(encoding="utf-8"))
    retriever = create_retriever(args.documents, args.index)
    print(json.dumps(evaluate_cases(retriever, cases, args.top_k), indent=2))


if __name__ == "__main__":
    main()
