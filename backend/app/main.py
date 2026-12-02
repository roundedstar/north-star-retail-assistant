from __future__ import annotations

from dotenv import load_dotenv

load_dotenv()

from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .indexing import DEFAULT_DOCUMENTS_DIR, DEFAULT_INDEX_DIR
from .generation import AnswerGenerationError, GeneratedAnswer, generate_answer
from .knowledge_management import (
    MAX_DOCUMENT_BYTES,
    KnowledgeManagementError,
    list_knowledge_documents,
    replace_document,
    set_document_active,
    upload_document,
)
from .retrieval import HybridRetriever
from .runtime import create_retriever


class QuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class DocumentStatusRequest(BaseModel):
    active: bool


@lru_cache(maxsize=1)
def get_retriever() -> HybridRetriever:
    return create_retriever(DEFAULT_DOCUMENTS_DIR, DEFAULT_INDEX_DIR)


def refresh_search_runtime() -> None:
    """Clear cached BM25/runtime state after a future upload service re-indexes docs."""
    get_retriever.cache_clear()


def answer_question(question: str, retriever: Any) -> dict[str, Any]:
    result = retriever.search(question, limit=5, mode="hybrid")
    matches = result["matches"]
    if result["abstained"]:
        return {
            "answer": "I couldn't find sufficiently relevant support in the active North Star knowledge documents. Please check with your Store Manager.",
            "citations": [],
            "abstained": True,
            "escalation_required": True,
            "relevance": result["relevance"],
        }

    generated = generate_answer(question, matches)
    by_id = {item["chunk_id"]: item for item in matches}
    requested_ids = generated.citation_ids
    citation_ids_are_valid = (
        len(set(requested_ids)) == len(requested_ids)
        and all(chunk_id in by_id for chunk_id in requested_ids)
    )
    if generated.abstained:
        if not citation_ids_are_valid:
            generated = GeneratedAnswer(
                answer="I couldn't verify source references that support an answer from the retrieved guidance.",
                citation_ids=[],
                abstained=True,
            )
        requested_ids = []
    elif not requested_ids or not citation_ids_are_valid:
        # A malformed/fabricated reference makes the generated answer unusable.
        generated = GeneratedAnswer(
            answer="I couldn't verify source references that support an answer from the retrieved guidance.",
            citation_ids=[],
            abstained=True,
        )
        requested_ids = []

    citations = [
        {
            key: by_id[chunk_id][key]
            for key in (
                "chunk_id", "document_id", "title", "version", "effective_from", "effective_to",
                "status", "section", "source_path", "content_hash",
            )
        }
        for chunk_id in requested_ids
    ]
    return {
        "answer": generated.answer,
        "citations": citations,
        "abstained": generated.abstained,
        "escalation_required": any(
            "store manager" in by_id[chunk_id]["text"].lower() for chunk_id in requested_ids
        ),
        "relevance": result["relevance"],
    }


def create_app(retriever_provider=get_retriever) -> FastAPI:
    app = FastAPI(title="North Star Retail Knowledge Assistant", version="0.2.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
    "http://localhost:3000",
    "http://localhost:3001",
],
        allow_methods=["GET", "POST", "PUT", "PATCH"],
        allow_headers=["Content-Type"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/ask")
    def ask(request: QuestionRequest) -> dict[str, Any]:
        try:
            return answer_question(request.question, retriever_provider())
        except AnswerGenerationError as error:
            raise HTTPException(status_code=503, detail="Answer generation is temporarily unavailable") from error

    def run_knowledge_operation(operation, *args, **kwargs):
        try:
            return operation(*args, documents_dir=DEFAULT_DOCUMENTS_DIR, refresh_runtime=refresh_search_runtime, **kwargs)
        except KnowledgeManagementError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    @app.get("/api/admin/knowledge")
    def knowledge_library() -> dict[str, Any]:
        try:
            return list_knowledge_documents(DEFAULT_DOCUMENTS_DIR)
        except Exception as error:
            raise HTTPException(status_code=500, detail="Could not load the knowledge library") from error

    async def read_upload(request: Request) -> bytes:
        content = bytearray()
        async for block in request.stream():
            if len(content) + len(block) > MAX_DOCUMENT_BYTES:
                raise HTTPException(status_code=413, detail="Markdown files must be 1 MB or smaller.")
            content.extend(block)
        return bytes(content)

    @app.post("/api/admin/knowledge/upload")
    async def knowledge_upload(request: Request, filename: str) -> dict[str, Any]:
        try:
            content = await read_upload(request)
            return await run_in_threadpool(
                run_knowledge_operation, upload_document, filename, content
            )
        except KnowledgeManagementError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    @app.put("/api/admin/knowledge/{document_id}/{version}")
    async def knowledge_replace(document_id: str, version: str, request: Request, filename: str) -> dict[str, Any]:
        try:
            content = await read_upload(request)
            return await run_in_threadpool(
                run_knowledge_operation, replace_document, document_id, version, filename, content
            )
        except KnowledgeManagementError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    @app.patch("/api/admin/knowledge/{document_id}/{version}/status")
    def knowledge_status(
        document_id: str,
        version: str,
        request: DocumentStatusRequest,
    ) -> dict[str, Any]:
        return run_knowledge_operation(set_document_active, document_id, version, request.active)

    return app


app = create_app()
