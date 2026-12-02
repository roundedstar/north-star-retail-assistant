"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { fetchApi } from "../../../lib/api";
import styles from "./knowledge.module.css";

type KnowledgeDocument = {
  document_id: string;
  title: string;
  version: string;
  status: "Active" | "Inactive";
  effective_from: string | null;
  source_path: string;
  indexed: boolean;
};

type Library = {
  documents: KnowledgeDocument[];
  summary: { total: number; active: number; inactive: number };
};

type OperationResult = {
  document: KnowledgeDocument;
  indexing: { embedded: number; unchanged: number; deleted: number; chunks: number };
};

export default function KnowledgePage() {
  const [library, setLibrary] = useState<Library | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    const response = await fetchApi("/api/admin/knowledge", { cache: "no-store" });
    setLibrary(await response.json() as Library);
  }, []);

  useEffect(() => {
    refresh()
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Could not load the library."))
      .finally(() => setLoading(false));
  }, [refresh]);

  async function submitUpload(event: FormEvent) {
    event.preventDefault();
    if (!file || busy) return;
    if (!file.name.toLowerCase().endsWith(".md")) {
      setError("Choose a Markdown file ending in .md.");
      return;
    }
    setBusy("upload");
    setError("");
    setNotice("");
    try {
      const response = await fetchApi(`/api/admin/knowledge/upload?filename=${encodeURIComponent(file.name)}`, {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: file,
      });
      const result = await response.json() as OperationResult;
      setNotice(`Uploaded and indexed ${result.document.title} (v${result.document.version}).`);
      setFile(null);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Upload or indexing failed.");
    } finally {
      setBusy(null);
    }
  }

  async function replaceDocument(document: KnowledgeDocument, event: ChangeEvent<HTMLInputElement>) {
    const replacement = event.target.files?.[0];
    event.target.value = "";
    if (!replacement || busy) return;
    if (!replacement.name.toLowerCase().endsWith(".md")) {
      setError("Choose a Markdown file ending in .md.");
      return;
    }
    const confirmed = window.confirm(
      `Replace “${document.title}” (${document.document_id}, v${document.version}) with ${replacement.name}? The current source file will be replaced and prior content will no longer be indexed.`
    );
    if (!confirmed) return;
    const key = `${document.document_id}:${document.version}`;
    setBusy(key);
    setError("");
    setNotice("");
    try {
      const path = `/api/admin/knowledge/${encodeURIComponent(document.document_id)}/${encodeURIComponent(document.version)}?filename=${encodeURIComponent(replacement.name)}`;
      const result = await (await fetchApi(path, {
        method: "PUT",
        headers: { "Content-Type": "application/octet-stream" },
        body: replacement,
      })).json() as OperationResult;
      setNotice(`Replaced and indexed ${result.document.title} (v${result.document.version}).`);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Replacement or indexing failed.");
    } finally {
      setBusy(null);
    }
  }

  async function changeStatus(document: KnowledgeDocument) {
    const active = document.status !== "Active";
    if (!active && !window.confirm(`Deactivate “${document.title}” (${document.document_id})? It will no longer be available to store-associate search.`)) {
      return;
    }
    const key = `${document.document_id}:${document.version}`;
    setBusy(key);
    setError("");
    setNotice("");
    try {
      const path = `/api/admin/knowledge/${encodeURIComponent(document.document_id)}/${encodeURIComponent(document.version)}/status`;
      const result = await (await fetchApi(path, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ active }),
      })).json() as OperationResult;
      setNotice(`${result.document.title} is now ${result.document.status.toLowerCase()} and indexed.`);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Status update or indexing failed.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <Link className={styles.back} href="/">← Store assistant</Link>
        <span className={styles.eyebrow}>NORTHSTAR · HEADQUARTERS</span>
        <h1>Knowledge library</h1>
        <p>Maintain the approved guidance used by store associates.</p>
      </header>

      {library && (
        <section className={styles.summary} aria-label="Knowledge library summary">
          <div><span>Total documents</span><strong>{library.summary.total}</strong></div>
          <div><span>Active</span><strong>{library.summary.active}</strong></div>
          <div><span>Inactive</span><strong>{library.summary.inactive}</strong></div>
        </section>
      )}

      <section className={styles.panel}>
        <div className={styles.sectionHeading}>
          <div><span className={styles.eyebrow}>ADD TO LIBRARY</span><h2>Upload a document</h2></div>
        </div>
        <form className={styles.upload} onSubmit={submitUpload}>
          <label className={styles.filePicker}>
            <span>{file ? file.name : "Choose a Markdown file (.md)"}</span>
            <input type="file" accept=".md,text/markdown,text/plain" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          </label>
          <button className={styles.primary} disabled={!file || Boolean(busy)} type="submit">
            {busy === "upload" ? "Indexing…" : "Upload and index"}
          </button>
        </form>
        <p className={styles.hint}>Use the existing YAML frontmatter conventions. Files are limited to 1 MB.</p>
      </section>

      {error && <div className={styles.error} role="alert">{error}</div>}
      {notice && <div className={styles.notice} role="status">{notice}</div>}

      <section className={styles.panel}>
        <div className={styles.sectionHeading}>
          <div><span className={styles.eyebrow}>SOURCE DOCUMENTS</span><h2>Current library</h2></div>
          <button className={styles.secondary} onClick={() => refresh().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Refresh failed."))} disabled={loading || Boolean(busy)}>Refresh</button>
        </div>
        {loading ? <p className={styles.empty}>Loading knowledge documents…</p> : library?.documents.length ? (
          <div className={styles.tableWrap}>
            <table>
              <thead><tr><th>Document</th><th>Version</th><th>Status</th><th>Effective from</th><th>Index</th><th>Actions</th></tr></thead>
              <tbody>{library.documents.map((document) => {
                const key = `${document.document_id}:${document.version}`;
                return <tr key={`${key}:${document.source_path}`}>
                  <td><strong>{document.title}</strong><small>{document.document_id}</small></td>
                  <td>v{document.version}</td>
                  <td><span className={`${styles.badge} ${document.status === "Active" ? styles.active : styles.inactive}`}>{document.status}</span></td>
                  <td>{document.effective_from ?? "—"}</td>
                  <td><span className={document.indexed ? styles.indexed : styles.notIndexed}>{document.indexed ? "Indexed" : "Not indexed"}</span></td>
                  <td><div className={styles.actions}>
                    <label className={styles.actionFile} aria-disabled={Boolean(busy)}>
                      Replace
                      <input type="file" accept=".md,text/markdown,text/plain" disabled={Boolean(busy)} onChange={(event) => void replaceDocument(document, event)} />
                    </label>
                    <button className={styles.textButton} disabled={Boolean(busy)} onClick={() => void changeStatus(document)}>
                      {busy === key ? "Indexing…" : document.status === "Active" ? "Deactivate" : "Activate"}
                    </button>
                  </div></td>
                </tr>;
              })}</tbody>
            </table>
          </div>
        ) : <p className={styles.empty}>No Markdown documents found in the knowledge directory.</p>}
      </section>
      <footer className={styles.footer}>Local demo · Changes are written to the project knowledge directory and indexed immediately.</footer>
    </main>
  );
}
