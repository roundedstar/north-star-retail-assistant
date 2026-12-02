"""Markdown policy loading and context-aware chunking."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    document_id: str
    title: str
    section: str
    version: str
    effective_from: str
    effective_to: str
    status: str
    category: str
    audience: str
    store_scope: str
    source_path: str
    content_hash: str
    text: str
    chunk_index: int

    def as_metadata(self, embedding_model: str | None = None) -> dict[str, str | int]:
        metadata = asdict(self)
        metadata.pop("text")
        if embedding_model:
            metadata["embedding_model"] = embedding_model
        return metadata


def _iso_date(value: Any) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (date,)):
        return value.isoformat()
    return str(value).strip()


def _frontmatter(content: str, path: Path) -> tuple[dict[str, Any], str]:
    normalized = content.lstrip("\ufeff")
    if not normalized.startswith("---\n"):
        return {}, normalized
    try:
        _, raw, body = normalized.split("---", 2)
    except ValueError as exc:
        raise ValueError(f"Malformed YAML frontmatter in {path}") from exc
    metadata = yaml.safe_load(raw) or {}
    if not isinstance(metadata, dict):
        raise ValueError(f"Expected YAML mapping in frontmatter: {path}")
    return metadata, body.lstrip("\r\n")


def _split_oversized_paragraph(paragraph: str, max_chars: int) -> list[str]:
    """Split only as a last resort, preferring sentence boundaries."""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", paragraph)
    if len(sentences) > 1:
        pieces: list[str] = []
        current = ""
        for sentence in sentences:
            candidate = f"{current} {sentence}".strip()
            if current and len(candidate) > max_chars:
                pieces.append(current)
                current = sentence
            else:
                current = candidate
        if current:
            pieces.append(current)
        return pieces
    # Preserve words and punctuation when an unusually long paragraph has no sentence marks.
    words = paragraph.split()
    pieces = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            pieces.append(current)
            current = word
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def load_markdown(path: Path, documents_root: Path, max_chars: int = 1800) -> list[KnowledgeChunk]:
    """Load a Markdown policy and chunk at heading/paragraph boundaries."""
    content = path.read_text(encoding="utf-8")
    metadata, body = _frontmatter(content, path)
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    title = str(metadata.get("title") or path.stem).strip()
    document_id = str(metadata.get("document_id") or path.stem).strip()
    version = str(metadata.get("version") or "1").strip().strip('"')
    if not document_id:
        raise ValueError(f"Document is missing document_id: {path}")

    # Each entry is one logical heading section. All steps and policy statements in a
    # paragraph remain together; adjacent paragraphs are packed up to max_chars.
    sections: list[tuple[str, list[str]]] = []
    heading_stack: list[tuple[int, str]] = []
    current_paragraph: list[str] = []
    current_section = "General guidance"
    in_fence = False

    def flush_paragraph() -> None:
        nonlocal current_paragraph
        paragraph = " ".join(line.strip() for line in current_paragraph).strip()
        if paragraph:
            if not sections or sections[-1][0] != current_section:
                sections.append((current_section, []))
            sections[-1][1].append(paragraph)
        current_paragraph = []

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            current_paragraph.append(line)
            continue
        heading = None if in_fence else re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if heading:
            flush_paragraph()
            level = len(heading.group(1))
            heading_text = heading.group(2).strip()
            if level == 1:
                if not metadata.get("title"):
                    title = heading_text
                continue
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, heading_text))
            current_section = " › ".join(value for _, value in heading_stack)
            continue
        if not stripped:
            flush_paragraph()
        else:
            current_paragraph.append(line)
    flush_paragraph()

    chunks: list[KnowledgeChunk] = []
    chunk_index = 0
    for section, paragraphs in sections:
        # A single long policy paragraph is only split if it exceeds the configured
        # chunk size; ordinary related steps remain together in the same section.
        expanded = [
            piece
            for paragraph in paragraphs
            for piece in ([paragraph] if len(paragraph) <= max_chars else _split_oversized_paragraph(paragraph, max_chars))
        ]
        packed: list[str] = []
        current = ""
        for paragraph in expanded:
            candidate = f"{current}\n\n{paragraph}".strip()
            if current and len(candidate) > max_chars:
                packed.append(current)
                current = paragraph
            else:
                current = candidate
        if current:
            packed.append(current)

        for text in packed:
            chunk_index += 1
            text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]
            identity = f"{document_id}\0{version}\0{section}\0{text_hash}"
            chunk_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()
            chunks.append(KnowledgeChunk(
                chunk_id=chunk_id,
                document_id=document_id,
                title=title,
                section=section,
                version=version,
                effective_from=_iso_date(metadata.get("effective_from")),
                effective_to=_iso_date(metadata.get("effective_to")),
                status=str(metadata.get("status") or "approved").strip().lower(),
                category=str(metadata.get("category") or "general"),
                audience=str(metadata.get("audience") or "all_store_team"),
                store_scope=str(metadata.get("store_scope") or "all_stores"),
                source_path=path.resolve().relative_to(documents_root.resolve()).as_posix(),
                content_hash=content_hash,
                text=text,
                chunk_index=chunk_index,
            ))
    return chunks


def load_documents(documents_dir: Path, max_chars: int = 1800) -> list[KnowledgeChunk]:
    documents_root = documents_dir.resolve()
    chunks = [
        chunk
        for path in sorted(documents_root.rglob("*.md"))
        for chunk in load_markdown(path, documents_root, max_chars=max_chars)
    ]
    seen_paths: dict[tuple[str, str], str] = {}
    for chunk in chunks:
        key = (chunk.document_id, chunk.version)
        previous = seen_paths.setdefault(key, chunk.source_path)
        if previous != chunk.source_path:
            raise ValueError(f"Duplicate document_id/version {key}: {previous} and {chunk.source_path}")
    return chunks
