from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.app import main
from backend.app.generation import AnswerGenerationError, GeneratedAnswer, generate_answer


def passage(chunk_id: str = "chunk-1") -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": "NS-SOP-002",
        "title": "Damaged Stock Handling SOP",
        "version": "1.0",
        "effective_from": "2026-01-01",
        "effective_to": "",
        "status": "approved",
        "section": "Review and disposition",
        "source_path": "damaged-stock.md",
        "content_hash": "abc123",
        "excerpt": "Place damaged stock in the designated area and notify the Store Manager.",
        "text": "Place damaged stock in the designated area and notify the Store Manager.",
    }


class Retriever:
    def __init__(self, *, abstained: bool = False, matches: list[dict] | None = None) -> None:
        self.abstained = abstained
        self.matches = matches if matches is not None else [passage()]

    def search(self, question: str, limit: int, mode: str) -> dict:
        return {
            "matches": self.matches,
            "abstained": self.abstained,
            "relevance": {"passed": not self.abstained, "reason": "test"},
        }


def test_normal_question_returns_conversational_answer_with_backend_citation(monkeypatch) -> None:
    monkeypatch.setattr(
        main,
        "generate_answer",
        lambda question, matches: GeneratedAnswer(
            answer="Place the damaged stock in the designated area, then notify the Store Manager.",
            citation_ids=["chunk-1"],
            abstained=False,
        ),
    )
    result = main.answer_question("What should I do with damaged stock?", Retriever())
    assert result["answer"].startswith("Place the damaged stock")
    assert result["abstained"] is False
    assert result["citations"] == [{key: value for key, value in passage().items() if key in {
        "chunk_id", "document_id", "title", "version", "effective_from", "effective_to",
        "status", "section", "source_path", "content_hash",
    }}]
    assert result["escalation_required"] is True
    assert result["relevance"]["passed"] is True


def test_retrieval_abstention_skips_generation(monkeypatch) -> None:
    def unexpected_call(*args, **kwargs):
        raise AssertionError("LLM must not be called for retrieval abstention")

    monkeypatch.setattr(main, "generate_answer", unexpected_call)
    result = main.answer_question("What is the parental leave policy?", Retriever(abstained=True, matches=[]))
    assert result["abstained"] is True
    assert result["citations"] == []
    assert result["escalation_required"] is True


def test_generation_abstention_returns_no_citations(monkeypatch) -> None:
    monkeypatch.setattr(
        main,
        "generate_answer",
        lambda question, matches: GeneratedAnswer(
            answer="I can't confirm that from the retrieved guidance.", citation_ids=[], abstained=True
        ),
    )
    result = main.answer_question("Can I substitute a similar product?", Retriever())
    assert result["abstained"] is True
    assert result["citations"] == []
    assert "can't confirm" in result["answer"]


def test_fabricated_citation_id_is_rejected_as_generation_abstention(monkeypatch) -> None:
    monkeypatch.setattr(
        main,
        "generate_answer",
        lambda question, matches: GeneratedAnswer(
            answer="Unsupported claim.", citation_ids=["fabricated-id"], abstained=False
        ),
    )
    result = main.answer_question("What should I do?", Retriever())
    assert result["abstained"] is True
    assert result["citations"] == []
    assert "couldn't verify source references" in result["answer"]


def test_gemini_structured_response_uses_pydantic_and_wraps_api_failure() -> None:
    class Models:
        def generate_content(self, **kwargs):
            assert kwargs["model"] == "test-model"
            assert kwargs["config"]["response_schema"] is GeneratedAnswer
            assert kwargs["config"]["response_mime_type"] == "application/json"
            assert "chunk-1" in kwargs["contents"]
            return SimpleNamespace(parsed=GeneratedAnswer(
                answer="Notify the Store Manager.", citation_ids=["chunk-1"], abstained=False
            ))

    answer = generate_answer("What next?", [passage()], client=SimpleNamespace(models=Models()), model="test-model")
    assert answer.citation_ids == ["chunk-1"]

    class FailingModels:
        def generate_content(self, **kwargs):
            raise OSError("network unavailable")

    with pytest.raises(AnswerGenerationError):
        generate_answer("What next?", [passage()], client=SimpleNamespace(models=FailingModels()))


def test_api_failure_maps_to_service_error_not_abstention(monkeypatch) -> None:
    def fail(question, matches):
        raise AnswerGenerationError("service unavailable")

    monkeypatch.setattr(main, "generate_answer", fail)
    app = main.create_app(lambda: Retriever())
    endpoint = next(route.endpoint for route in app.routes if getattr(route, "path", None) == "/api/ask")
    with pytest.raises(HTTPException) as error:
        endpoint(main.QuestionRequest(question="What should I do with damaged stock?"))
    assert error.value.status_code == 503
    assert error.value.detail == "Answer generation is temporarily unavailable"
