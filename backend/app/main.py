from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .retrieval import LocalKeywordRetriever

ROOT = Path(__file__).resolve().parents[2]
retriever = LocalKeywordRetriever(ROOT / "data" / "documents")

app = FastAPI(title="Northstar Store Operations Assistant", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/ask")
def ask(request: QuestionRequest) -> dict:
    matches = retriever.search(request.question, limit=3)
    if not matches or matches[0]["score"] < 0.25:
        return {
            "answer": "I couldn't find enough support in the available Northstar documents to answer that. Please check with your Store Manager.",
            "citations": [],
            "abstained": True,
            "escalation_required": True,
        }

    citations = [
        {key: item[key] for key in ("document_id", "title", "version", "effective_from", "section")}
        for item in matches if item["score"] >= 0.25
    ]
    # This is an intentionally transparent retrieval preview, not an LLM-generated answer.
    relevant = [item for item in matches if item["score"] >= 0.25]
    excerpts = "\n\n".join(f"{item['title']} — {item['section']}: {item['excerpt']}" for item in relevant)
    return {
        "answer": f"I found these relevant procedure excerpts. Review the cited source for the full steps and exceptions:\n\n{excerpts}",
        "citations": citations,
        "abstained": False,
        "escalation_required": any("store manager" in item["text"].lower() for item in relevant),
    }
