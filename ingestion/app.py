"""LexTrace API — FastAPI service (the working demo backend).

Endpoints mirror the planned Spring Boot API (see backend/), so the
frontend works unchanged when the Spring Boot layer is wired up.
Retrieval-only: every search hit is a verbatim passage with document,
clause and page — no generated answers.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from db import BASE, Store, sha256_file
from embed import available as embed_available, embed as embed_texts, model_name
from ingest import ingest_file
from search import search as hybrid_search

UPLOADS_DIR = Path(os.environ.get("UPLOADS_DIR", BASE / "uploads"))
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="LexTrace API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])
_store = Store()


@app.get("/api/health")
def health():
    n_docs, n_chunks = _store.counts()
    return {"status": "ok", "documents": n_docs, "chunks": n_chunks,
            "embedding_model": model_name() if embed_available() else None,
            "embeddings_enabled": embed_available(),
            "backend": __import__("db").backend()}


@app.get("/api/documents")
def list_documents():
    return _store.list_documents()


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str):
    doc = _store.get_document(doc_id)
    if not doc:
        raise HTTPException(404, "document not found")
    return doc


@app.get("/api/documents/{doc_id}/pdf")
def get_pdf(doc_id: str, page: int | None = None,
            highlight: str | None = None):
    doc = _store.get_document(doc_id)
    if not doc:
        raise HTTPException(404, "document not found")
    for folder in (UPLOADS_DIR, BASE / "samples"):
        path = folder / doc["filename"]
        if path.exists():
            if highlight:
                # Return a copy of the PDF with the matched passage
                # highlighted on the hit page, so the reader can see
                # exactly what to read. The original file is untouched.
                try:
                    import fitz
                    pdf = fitz.open(path)
                    words = highlight.replace("—", " ").replace("-", " ").split()
                    phrases = [" ".join(words[i:i + 5])
                               for i in range(0, min(len(words), 80), 5)]
                    pages = ([page - 1] if page and 1 <= page <= len(pdf)
                             else range(len(pdf)))
                    for pno in pages:
                        pg = pdf[pno]
                        for phrase in phrases:
                            for rect in pg.search_for(phrase):
                                annot = pg.add_highlight_annot(rect)
                                annot.set_colors(stroke=(1, 0.85, 0))
                                annot.update()
                    data = pdf.tobytes()
                    pdf.close()
                    return Response(
                        content=data, media_type="application/pdf",
                        headers={"Content-Disposition":
                                 f'inline; filename="{doc["filename"]}"'})
                except Exception:
                    pass  # fall through to the plain PDF below
            return FileResponse(path, media_type="application/pdf",
                                filename=doc["filename"],
                                content_disposition_type="inline")
    raise HTTPException(404, "PDF file not found on disk")


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "only PDF files are accepted")
    # Keep only the file name (no folders), so any PDF from anywhere works.
    safe_name = Path(file.filename).name
    path = UPLOADS_DIR / safe_name
    content = await file.read()
    if not content:
        raise HTTPException(400, "the uploaded file is empty")
    path.write_bytes(content)
    sha = sha256_file(path)
    existing = [d for d in _store.list_documents() if d["id"] == _store.doc_id(sha)]
    if existing:
        # Already indexed: chunks/embeddings are stored in the database,
        # so return instantly instead of re-embedding the whole PDF.
        doc = existing[0]
        return {"id": doc["id"], "title": doc["title"],
                "doc_type": doc["doc_type"], "pages": doc["pages"],
                "chunks": 0, "embedded": True, "duplicate": True}
    try:
        result = ingest_file(_store, path)
    except Exception as e:  # noqa: BLE001 - show the real reason in the UI
        raise HTTPException(
            400, f"could not index this PDF: {e}. "
                 "If it is a scanned/image-only PDF, it has no readable "
                 "text and needs OCR first.") from e
    if result["chunks"] == 0:
        raise HTTPException(
            400, "no readable text found in this PDF — it looks like a "
                 "scanned/image-only PDF, which needs OCR before indexing.")
    result["duplicate"] = bool(existing)
    return result


@app.post("/api/ingest")
def ingest_all():
    indexed = []
    for folder in (BASE / "samples", UPLOADS_DIR):
        for pdf in sorted(folder.glob("*.pdf")):
            indexed.append(ingest_file(_store, pdf))
    return {"indexed": indexed}


@app.get("/api/search")
def search(q: str = Query(..., min_length=1),
           doc_type: str | None = None,
           clause_type: str | None = None,
           limit: int = Query(10, ge=1, le=50)):
    t0 = time.time()
    qvec = None
    if embed_available():
        vecs = embed_texts([q])
        qvec = vecs[0] if vecs is not None else None
    hits = hybrid_search(_store, q, qvec, doc_type=doc_type,
                         clause_type=clause_type, limit=limit)
    return {"query": q, "count": len(hits),
            "took_ms": round((time.time() - t0) * 1000),
            "results": hits}
