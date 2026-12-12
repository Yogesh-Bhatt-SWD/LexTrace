import { useEffect, useState } from "react";

const DOC_TYPES = ["", "Employment", "NDA", "Lease", "Vendor", "Service", "IP", "Procurement"];

function highlight(text, query) {
  const terms = query.toLowerCase().split(/\s+/).filter((t) => t.length > 2);
  if (!terms.length) return text;
  const re = new RegExp(`(${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  const parts = text.split(re);
  return parts.map((p, i) =>
    terms.includes(p.toLowerCase()) ? <mark key={i}>{p}</mark> : <span key={i}>{p}</span>
  );
}

export default function App() {
  const [view, setView] = useState("home"); // home | results | viewer
  const [query, setQuery] = useState("");
  const [docType, setDocType] = useState("");
  const [clauseType, setClauseType] = useState("");
  const [results, setResults] = useState([]);
  const [tookMs, setTookMs] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [health, setHealth] = useState(null);
  const [docs, setDocs] = useState([]);
  const [viewer, setViewer] = useState(null); // {result, doc, hitIndex}
  const [recent, setRecent] = useState(() => {
    try { return JSON.parse(localStorage.getItem("lextrace-recent") || "[]"); } catch { return []; }
  });
  const [uploadMsg, setUploadMsg] = useState("");

  useEffect(() => {
    fetch("/api/health").then((r) => r.json()).then(setHealth).catch(() => {});
    fetch("/api/documents").then((r) => r.json()).then(setDocs).catch(() => {});
  }, []);

  async function doSearch(q, type) {
    const term = (q ?? query).trim();
    if (!term) return;
    setLoading(true); setError(""); setView("results");
    try {
      const params = new URLSearchParams({ q: term, limit: "10" });
      if (type ?? docType) params.set("doc_type", type ?? docType);
      if (clauseType) params.set("clause_type", clauseType);
      const r = await fetch(`/api/search?${params}`);
      if (!r.ok) throw new Error(`Search failed (${r.status})`);
      const data = await r.json();
      setResults(data.results); setTookMs(data.took_ms);
      const next = [term, ...recent.filter((x) => x !== term)].slice(0, 5);
      setRecent(next); localStorage.setItem("lextrace-recent", JSON.stringify(next));
    } catch (e) {
      setError(e.message || "Search failed. Please retry.");
      setResults([]);
    } finally { setLoading(false); }
  }

  async function openViewer(result, hitIndex) {
    const doc = await fetch(`/api/documents/${result.document_id}`).then((r) => r.json());
    setViewer({ result, doc, hitIndex });
    setView("viewer");
  }

  function stepHit(dir) {
    if (!viewer) return;
    const next = viewer.hitIndex + dir;
    if (next < 0 || next >= results.length) return;
    openViewer(results[next], next);
  }

  async function uploadFile(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadMsg(`Uploading and indexing ${file.name}… large PDFs can take a few minutes, please wait.`);
    const fd = new FormData(); fd.append("file", file);
    try {
      const r = await fetch("/api/upload", { method: "POST", body: fd });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Upload failed");
      setUploadMsg(data.duplicate
        ? `Already indexed: ${data.title} (${data.pages} pages). No duplicate created.`
        : `Indexed: ${data.title} — ${data.pages} pages, ${data.chunks} chunks.`);
      const h = await fetch("/api/health").then((x) => x.json()); setHealth(h);
      const d = await fetch("/api/documents").then((x) => x.json()); setDocs(d);
    } catch (err) { setUploadMsg(`Upload failed: ${err.message}`); }
  }

  const hit = viewer?.result;

  return (
    <div>
      <header className="topbar">
        <div className="brand">LexTrace<small>Legal Document Search</small></div>
        <nav>
          <a href="#" onClick={(e) => { e.preventDefault(); setView("home"); }}>Search</a>
          <a href="#" onClick={(e) => { e.preventDefault(); setView("home"); }}>Upload</a>
          <a href="https://github.com/Yogesh-Bhatt-SWD/LexTrace" target="_blank" rel="noreferrer">GitHub</a>
        </nav>
      </header>

      {view === "viewer" && viewer ? (
        <main className="page">
          <button className="back" onClick={() => setView("results")}>← Back to results</button>
          <div className="viewer-head">
            <h1>{viewer.doc.title}</h1>
            <p className="crumb">{hit.clause} — Page {hit.page} — {viewer.doc.doc_type} — {viewer.doc.pages} pages</p>
            <div className="nav">
              <button onClick={() => stepHit(-1)} disabled={viewer.hitIndex <= 0}>← Previous hit</button>
              <button onClick={() => stepHit(1)} disabled={viewer.hitIndex >= results.length - 1}>Next hit →</button>
              <span className="pageno">Hit {viewer.hitIndex + 1} of {results.length} · Page {hit.page}</span>
            </div>
          </div>
          <div className="viewer-layout">
            <aside className="toc">
              <h3>Clauses in this document</h3>
              {(viewer.doc.clauses || []).map((c) => (
                <button key={c.clause} onClick={() => {
                  // Jump the viewer to the clause's first page.
                  const f = document.querySelector(".viewer-main iframe");
                  if (f) f.src = `/api/documents/${viewer.doc.id}/pdf#page=${c.page}`;
                }}>
                  {c.clause}<span className="pg">p. {c.page}</span>
                </button>
              ))}
            </aside>
            <div className="viewer-main">
              <p className="hit-passage">{highlight(hit.passage, query)}</p>
              <iframe title="Original PDF" src={`/api/documents/${viewer.doc.id}/pdf?page=${hit.page}&highlight=${encodeURIComponent((hit.passage || "").slice(0, 600))}#page=${hit.page}`} />
              <p className="meta">The matched passage is highlighted in yellow on page {hit.page} — that is the part to read. Retrieval only — this is the original document. LexTrace does not generate or rewrite legal text.</p>
            </div>
          </div>
        </main>
      ) : (
        <main className="page">
          <section className="search-hero">
            <h1>Search contracts by meaning, not just keywords</h1>
            <p>Ask in plain language. LexTrace returns the exact clause and page — never a generated answer.</p>
            <form className="search-row" onSubmit={(e) => { e.preventDefault(); doSearch(); }}>
              <input value={query} onChange={(e) => setQuery(e.target.value)}
                placeholder="e.g. landlord terminates lease if rent is unpaid" aria-label="Search contracts" />
              <button type="submit">Search</button>
            </form>
            <div className="filters">
              <label>Document type{" "}
                <select value={docType} onChange={(e) => setDocType(e.target.value)}>
                  {DOC_TYPES.map((t) => <option key={t} value={t}>{t || "All types"}</option>)}
                </select>
              </label>
              <label>Clause type{" "}
                <input value={clauseType} onChange={(e) => setClauseType(e.target.value)}
                  placeholder="e.g. Termination" />
              </label>
            </div>
          </section>

          {view === "home" && (
            <>
              <div className="meta">
                {health ? <p>{health.documents} documents indexed · {health.chunks} clauses indexed
                  {health.embedding_model ? ` · embeddings: ${health.embedding_model}` : " · BM25-only search"}</p>
                  : <p>Loading index…</p>}
                {recent.length > 0 && (
                  <p>Recent searches: {recent.map((r, i) => (
                    <span key={r}>{i > 0 && " · "}<button onClick={() => { setQuery(r); doSearch(r); }}>{r}</button></span>
                  ))}</p>
                )}
              </div>
              <div className="upload-box">
                <h3>Upload a PDF</h3>
                <input type="file" accept="application/pdf" onChange={uploadFile} />
                <span className="status">{uploadMsg}</span>
                <p className="status">Uploaded PDFs are indexed (text, clauses, embeddings) and become searchable. Duplicates are detected by file hash.</p>
              </div>
            </>
          )}

          {view === "results" && (
            <div className="results-layout">
              <aside className="facets">
                <h3>Refine results</h3>
                <label>Document type
                  <select value={docType} onChange={(e) => { setDocType(e.target.value); if (query) doSearch(query, e.target.value); }}>
                    {DOC_TYPES.map((t) => <option key={t} value={t}>{t || "All types"}</option>)}
                  </select>
                </label>
                <label>Clause type
                  <input value={clauseType} onChange={(e) => setClauseType(e.target.value)} placeholder="e.g. Termination" />
                </label>
                <p className="meta">{docs.length} documents in the index.</p>
              </aside>
              <div className="results">
                {loading ? (
                  <div>{[1, 2, 3].map((i) => <div className="skeleton" key={i}><div style={{ width: "60%" }} /><div style={{ width: "90%" }} /><div style={{ width: "40%" }} /></div>)}</div>
                ) : error ? (
                  <div className="error"><strong>Search failed.</strong> {error} <button onClick={() => doSearch()}>Retry</button></div>
                ) : (
                  <>
                    <p className="results-head">
                      {results.length > 0
                        ? `${results.length} results for “${query}”${tookMs != null ? ` in ${tookMs} ms` : ""}`
                        : `Nothing found for “${query}” — this information is not in the indexed documents. LexTrace does not generate answers, so it shows nothing rather than guessing.`}
                    </p>
                    {results.map((r, i) => (
                      <article className="result" key={`${r.document_id}-${r.page}-${i}`}>
                        <h2><a href="#" onClick={(e) => { e.preventDefault(); openViewer(r, i); }}>{r.document_title}</a></h2>
                        <p className="crumb">{r.clause} · Page {r.page} · {r.doc_type}</p>
                        <p className="passage">{highlight(r.passage, query)}</p>
                        <button className="open" onClick={() => openViewer(r, i)}>Open p. {r.page}</button>
                      </article>
                    ))}
                  </>
                )}
              </div>
            </div>
          )}
        </main>
      )}
    </div>
  );
}
