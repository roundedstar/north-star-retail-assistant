"""Small file-backed operations for the local knowledge management demo."""

from __future__ import annotations

import os
import re
import tempfile
import threading
import uuid
from dataclasses import asdict
from functools import wraps
from pathlib import Path
from typing import Any, Callable

import yaml

from .documents import KnowledgeChunk, load_documents, load_markdown
from .embeddings import DEFAULT_MODEL
from .indexing import DEFAULT_DOCUMENTS_DIR, DEFAULT_INDEX_DIR, IndexReport, index_documents
from .vector_store import ChromaVectorStore


MAX_DOCUMENT_BYTES = 1_000_000
_DOCUMENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_MANAGEMENT_LOCK = threading.RLock()


def _serialized(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with _MANAGEMENT_LOCK:
            return function(*args, **kwargs)
    return wrapped


class KnowledgeManagementError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _index_current_sources(documents_dir: Path) -> IndexReport:
    model_name = os.getenv("NORTHSTAR_EMBEDDING_MODEL", DEFAULT_MODEL)
    return index_documents(documents_dir, DEFAULT_INDEX_DIR, model_name=model_name)


def _validated_filename(filename: str) -> str:
    if (
        not filename
        or filename in {".", ".."}
        or "\x00" in filename
        or any(ord(char) < 32 for char in filename)
        or "/" in filename
        or "\\" in filename
        or Path(filename).name != filename
        or Path(filename).suffix.lower() != ".md"
    ):
        raise KnowledgeManagementError("Choose a Markdown file with a simple filename ending in .md.")
    return filename


def _decode_markdown(content: bytes) -> str:
    if len(content) > MAX_DOCUMENT_BYTES:
        raise KnowledgeManagementError("Markdown files must be 1 MB or smaller.", 413)
    if not content.strip() or b"\x00" in content:
        raise KnowledgeManagementError("The Markdown file is empty or contains invalid binary content.")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise KnowledgeManagementError("The Markdown file must use UTF-8 encoding.") from error


def _parse_upload(filename: str, content: bytes, documents_dir: Path) -> tuple[str, list[KnowledgeChunk]]:
    filename = _validated_filename(filename)
    text = _decode_markdown(content)
    # Parse through the shared loader outside the knowledge tree so concurrent
    # indexing cannot mistake a staging file for a source document.
    with tempfile.TemporaryDirectory(prefix="northstar-upload-") as staging:
        staged_path = Path(staging) / filename
        staged_path.write_text(text, encoding="utf-8")
        try:
            chunks = load_markdown(staged_path, Path(staging))
        except (OSError, ValueError, yaml.YAMLError) as error:
            raise KnowledgeManagementError(f"Invalid Markdown document: {error}") from error
    if not chunks:
        raise KnowledgeManagementError("The Markdown file must contain at least one non-empty section.")
    for chunk in chunks:
        if not _DOCUMENT_ID_RE.fullmatch(chunk.document_id):
            raise KnowledgeManagementError("document_id must use letters, numbers, dots, underscores, or hyphens.")
        if not _VERSION_RE.fullmatch(chunk.version):
            raise KnowledgeManagementError("version must use letters, numbers, dots, underscores, or hyphens.")
    return text, chunks


def _document_rows(
    documents_dir: Path = DEFAULT_DOCUMENTS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
) -> list[dict[str, Any]]:
    chunks = load_documents(documents_dir)
    documents: dict[tuple[str, str, str], KnowledgeChunk] = {}
    for chunk in chunks:
        documents.setdefault((chunk.document_id, chunk.version, chunk.source_path), chunk)

    model_name = model_name or os.getenv("NORTHSTAR_EMBEDDING_MODEL", DEFAULT_MODEL)
    try:
        indexed = {
            record["chunk_id"]: record
            for record in ChromaVectorStore(index_dir, model_name).get_records()
        }
    except Exception:
        indexed = {}

    rows = []
    for (document_id, version, source_path), first_chunk in sorted(documents.items()):
        document_chunks = [
            chunk for chunk in chunks
            if (chunk.document_id, chunk.version, chunk.source_path) == (document_id, version, source_path)
        ]
        is_indexed = all(
            chunk.chunk_id in indexed
            and indexed[chunk.chunk_id].get("metadata", {}).get("content_hash") == chunk.content_hash
            and indexed[chunk.chunk_id].get("metadata", {}).get("status") == chunk.status
            for chunk in document_chunks
        )
        rows.append({
            "document_id": document_id,
            "title": first_chunk.title,
            "version": version,
            "status": "Active" if first_chunk.status == "approved" else "Inactive",
            "effective_from": first_chunk.effective_from or None,
            "source_path": source_path,
            "indexed": is_indexed,
        })
    return rows


@_serialized
def list_knowledge_documents(
    documents_dir: Path = DEFAULT_DOCUMENTS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
) -> dict[str, Any]:
    documents = _document_rows(documents_dir, index_dir, model_name)
    active = sum(document["status"] == "Active" for document in documents)
    return {
        "documents": documents,
        "summary": {"total": len(documents), "active": active, "inactive": len(documents) - active},
    }


def _find_document(
    document_id: str,
    version: str,
    documents_dir: Path,
    index_dir: Path,
    model_name: str | None,
) -> tuple[dict[str, Any], Path]:
    matches = [
        row for row in _document_rows(documents_dir, index_dir, model_name)
        if row["document_id"] == document_id and row["version"] == version
    ]
    if not matches:
        raise KnowledgeManagementError("Knowledge document not found.", 404)
    row = matches[0]
    path = (documents_dir / row["source_path"]).resolve()
    if path.parent != documents_dir.resolve() and documents_dir.resolve() not in path.parents:
        raise KnowledgeManagementError("Document path is outside the knowledge directory.", 400)
    return row, path


def _set_status(text: str, status: str) -> str:
    frontmatter = re.match(r"\A(\ufeff?---[ \t]*\r?\n)(.*?)(\r?\n---[ \t]*\r?\n)(.*)\Z", text, re.DOTALL)
    if frontmatter:
        opening, metadata, closing, body = frontmatter.groups()
        status_line = re.compile(r"(?m)^status\s*:\s*.*$")
        if status_line.search(metadata):
            metadata = status_line.sub(f"status: {status}", metadata, count=1)
        else:
            metadata = f"{metadata.rstrip()}\nstatus: {status}"
        return f"{opening}{metadata}{closing}{body}"
    return f"---\nstatus: {status}\n---\n\n{text}"


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_bytes(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _save_and_index(
    path: Path,
    new_content: bytes,
    *,
    documents_dir: Path,
    indexer: Callable[[Path], IndexReport],
    refresh_runtime: Callable[[], None],
) -> IndexReport:
    previous = path.read_bytes() if path.exists() else None
    _atomic_write(path, new_content)
    try:
        report = indexer(documents_dir)
    except Exception as error:
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            _atomic_write(path, previous)
        try:
            # Restore index records if a provider failed after a partial upsert.
            indexer(documents_dir)
        except Exception:
            pass
        finally:
            refresh_runtime()
        raise KnowledgeManagementError(
            "The document was not saved because indexing failed; the previous file was restored.", 503
        ) from error
    refresh_runtime()
    return report


def _result(
    document_id: str,
    version: str,
    report: IndexReport,
    documents_dir: Path,
    index_dir: Path,
    model_name: str | None,
) -> dict[str, Any]:
    documents = list_knowledge_documents(documents_dir, index_dir, model_name)["documents"]
    document = next(
        row for row in documents if row["document_id"] == document_id and row["version"] == version
    )
    return {"document": document, "indexing": asdict(report)}


@_serialized
def upload_document(
    filename: str,
    content: bytes,
    *,
    documents_dir: Path = DEFAULT_DOCUMENTS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
    indexer: Callable[[Path], IndexReport] = _index_current_sources,
    refresh_runtime: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    filename = _validated_filename(filename)
    text, chunks = _parse_upload(filename, content, documents_dir)
    document_id, version = chunks[0].document_id, chunks[0].version
    if any(chunk.document_id == document_id for chunk in load_documents(documents_dir)):
        raise KnowledgeManagementError("A document with this document_id already exists. Use Replace to update it.", 409)
    path = (documents_dir / filename).resolve()
    if path.parent != documents_dir.resolve() or path.exists():
        raise KnowledgeManagementError("A file with this name already exists; choose a different filename.", 409)
    report = _save_and_index(
        path, text.encode("utf-8"), documents_dir=documents_dir,
        indexer=indexer, refresh_runtime=refresh_runtime,
    )
    return _result(document_id, version, report, documents_dir, index_dir, model_name)


@_serialized
def replace_document(
    document_id: str,
    version: str,
    filename: str,
    content: bytes,
    *,
    documents_dir: Path = DEFAULT_DOCUMENTS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
    indexer: Callable[[Path], IndexReport] = _index_current_sources,
    refresh_runtime: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    existing, path = _find_document(document_id, version, documents_dir, index_dir, model_name)
    filename = _validated_filename(filename)
    text, chunks = _parse_upload(filename, content, documents_dir)
    updated = chunks[0]
    if updated.document_id != document_id:
        raise KnowledgeManagementError("Replacement document_id must match the document being replaced.")
    if updated.version == version:
        raise KnowledgeManagementError("Increase the document version before replacing its content.")
    # Preserve the existing activation state during content replacement.
    text = _set_status(text, "approved" if existing["status"] == "Active" else "inactive")
    # Keep path identity stable: the configured source file is replaced in place.
    report = _save_and_index(
        path, text.encode("utf-8"), documents_dir=documents_dir,
        indexer=indexer, refresh_runtime=refresh_runtime,
    )
    return _result(document_id, updated.version, report, documents_dir, index_dir, model_name)


@_serialized
def set_document_active(
    document_id: str,
    version: str,
    active: bool,
    *,
    documents_dir: Path = DEFAULT_DOCUMENTS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
    indexer: Callable[[Path], IndexReport] = _index_current_sources,
    refresh_runtime: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    _, path = _find_document(document_id, version, documents_dir, index_dir, model_name)
    try:
        original = path.read_text(encoding="utf-8")
    except OSError as error:
        raise KnowledgeManagementError("Could not read the knowledge document.", 500) from error
    updated = _set_status(original, "approved" if active else "inactive")
    report = _save_and_index(
        path, updated.encode("utf-8"), documents_dir=documents_dir,
        indexer=indexer, refresh_runtime=refresh_runtime,
    )
    return _result(document_id, version, report, documents_dir, index_dir, model_name)
