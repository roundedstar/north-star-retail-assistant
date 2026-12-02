import re
from pathlib import Path

STOP_WORDS = {
    "what", "when", "where", "which", "who", "how", "should", "could", "would",
    "can", "does", "did", "the", "and", "for", "with", "from", "into", "that",
    "this", "have", "has", "are", "was", "were", "you", "your", "our", "their",
    "about", "want", "wants", "item", "store", "northstar",
}


def terms(text: str) -> set[str]:
    return {
        word for word in re.findall(r"[a-z0-9]+", text.lower())
        if len(word) > 2 and word not in STOP_WORDS
    }


class LocalKeywordRetriever:
    """Small transparent baseline; replace with governed hybrid retrieval in Milestone 1."""

    def __init__(self, documents_dir: Path) -> None:
        self.chunks = []
        for path in sorted(documents_dir.glob("*.md")):
            content = path.read_text(encoding="utf-8")
            metadata = {}
            body_lines = []
            in_frontmatter = False
            for line in content.splitlines():
                if line.strip() == "---":
                    in_frontmatter = not in_frontmatter
                    continue
                if in_frontmatter and ":" in line:
                    key, value = line.split(":", 1)
                    metadata[key.strip()] = value.strip().strip('"')
                elif not in_frontmatter:
                    body_lines.append(line)
            section = "Overview"
            for line in body_lines:
                if line.startswith("## "):
                    section = line[3:].strip()
                elif len(line.strip()) > 40:
                    text = line.strip().lstrip("- ")
                    self.chunks.append({
                        "document_id": metadata.get("document_id", path.stem),
                        "title": metadata.get("title", path.stem),
                        "version": metadata.get("version", "unknown"),
                        "effective_from": metadata.get("effective_from", "unknown"),
                        "status": metadata.get("status", "unknown"),
                        "section": section,
                        "text": text,
                        "terms": terms(text),
                    })

    def search(self, query: str, limit: int = 3) -> list[dict]:
        query_terms = terms(query)
        if not query_terms:
            return []
        ranked = []
        for chunk in self.chunks:
            if chunk["status"].lower() != "approved":
                continue
            overlap = len(query_terms & chunk["terms"])
            score = overlap / len(query_terms)
            if score >= 0.25:
                ranked.append({**chunk, "score": score, "excerpt": chunk["text"]})
        return sorted(ranked, key=lambda item: item["score"], reverse=True)[:limit]
