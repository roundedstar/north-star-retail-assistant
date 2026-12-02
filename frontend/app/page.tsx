"use client";

import { FormEvent, useState } from "react";
import { ApiHttpError, fetchApi } from "../lib/api";

type Citation = { title: string; version: string; effective_from: string; section: string };
type Message = { role: "user" | "assistant"; text: string; citations?: Citation[]; abstained?: boolean };

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const value = question.trim();
    if (!value || loading) return;
    setMessages((old) => [...old, { role: "user", text: value }]);
    setQuestion("");
    setLoading(true);
    try {
      const response = await fetchApi("/api/ask", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: value }),
      });
      const result = await response.json();
      setMessages((old) => [...old, { role: "assistant", text: result.answer, citations: result.citations, abstained: result.abstained }]);
    } catch (error) {
      const message = error instanceof ApiHttpError
        ? `The assistant service returned HTTP ${error.status}: ${error.message}`
        : "I can’t reach the assistant service right now. Check that the local API is running.";
      setMessages((old) => [...old, { role: "assistant", text: message }]);
    } finally { setLoading(false); }
  }

  return <main className="shell">
    <aside className="rail"><div className="brand-mark">N</div><span className="rail-label">NORTHSTAR<br/>STORE OPS</span><div className="rail-rule"/><span className="rail-icon active">✳</span><span className="rail-icon">▤</span><div className="rail-bottom">AU</div></aside>
    <section className="workspace">
      <header className="topbar"><div><span className="eyebrow">OPERATIONS KNOWLEDGE</span><h1>Store assistant</h1></div><div className="status"><i/> Fictional demo environment</div></header>
      <div className="content">
        <div className="intro"><div className="spark">✳</div><p className="eyebrow">YOUR STORE SIDEKICK</p><h2>Good morning.<br/><em>What can I help with?</em></h2><p className="sub">Ask a question about store procedures. Answers come from Northstar’s fictional operating guides.</p></div>
        {messages.length === 0 ? <div className="suggestions"><button onClick={() => setQuestion("A customer wants to return an item without a receipt. What should I do?")}><span>01</span><div><b>Returns & exchanges</b><small>Handle a return without a receipt</small></div><span className="arrow">↗</span></button><button onClick={() => setQuestion("What should I do with damaged stock?")}><span>02</span><div><b>Damaged stock</b><small>Log and isolate a damaged item</small></div><span className="arrow">↗</span></button><button onClick={() => setQuestion("How do I report an inventory discrepancy?")}><span>03</span><div><b>Inventory accuracy</b><small>Resolve a stock count mismatch</small></div><span className="arrow">↗</span></button></div> : <div className="thread">{messages.map((m, i) => <article className={`message ${m.role}`} key={i}><div className="message-label">{m.role === "user" ? "YOU" : "NORTHSTAR ASSISTANT"}</div><p>{m.text}</p>{m.citations?.length ? <div className="citations">{m.citations.map((c, j) => <div className="citation" key={j}><span>↗</span><div><b>{c.title}</b><small>{c.section} · v{c.version} · effective {c.effective_from}</small></div></div>)}</div> : null}{m.abstained ? <small className="escalate">Manager review recommended</small> : null}</article>)}{loading && <div className="typing">Finding relevant guidance<span>···</span></div>}</div>}
        <form className="composer" onSubmit={submit}><textarea aria-label="Ask a store operations question" placeholder="Ask about a store procedure…" value={question} onChange={(e) => setQuestion(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} rows={2}/><div className="composer-footer"><span>Answers are grounded in fictional Northstar guides</span><button disabled={!question.trim() || loading} aria-label="Send question">↑</button></div></form>
        <footer>For guidance only · Follow approved policy and use your judgement</footer>
      </div>
    </section>
  </main>;
}
