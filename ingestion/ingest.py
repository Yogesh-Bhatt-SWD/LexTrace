"""Ingest PDFs: extract text page-by-page, clause-chunk, embed, store.

Usage:
    python ingest.py --dir ../samples        # index every PDF in a folder
    python ingest.py --file ../uploads/x.pdf # index one PDF
    python ingest.py --dir ../samples --no-embed   # BM25-only (offline)
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import fitz  # PyMuPDF

from chunk import chunk_pages
from db import Store, sha256_file
from embed import embed as embed_texts


def extract_pages(path: Path) -> list[tuple[int, str]]:
    """Page-by-page text, with the generator's running header/footer
    ("SAMPLE — Dummy Data ..." / "Page N") stripped so it cannot leak
    into chunks and search snippets."""
    out = []
    with fitz.open(path) as pdf:
        for i, page in enumerate(pdf):
            lines = []
            for line in page.get_text().splitlines():
                s = line.strip()
                if not s or s.startswith("SAMPLE — Dummy Data") or re.match(r"^Page \d+$", s):
                    continue
                lines.append(line)
            out.append((i + 1, "\n".join(lines)))
    return out


def pdf_title(path: Path, fallback: str) -> str:
    try:
        with fitz.open(path) as pdf:
            return pdf.metadata.get("title") or fallback
    except Exception:
        return fallback


def ingest_file(store: Store, path: Path, doc_type: str | None = None,
                do_embed: bool = True) -> dict:
    sha = sha256_file(path)
    pages = extract_pages(path)
    title = pdf_title(path, path.stem.replace("-", " ").replace("_", " ").title())
    dtype = doc_type or _guess_type(path.stem)
    chunks = chunk_pages(pages)
    if not chunks:
        # Scanned/image-only PDF: no readable text. Do not add an empty
        # document to the index; the caller reports this to the user.
        return {"id": None, "title": title, "doc_type": dtype,
                "pages": len(pages), "chunks": 0, "embedded": False}
    did = store.upsert_document(title, dtype, path.name, len(pages), sha)
    embeddings = None
    if do_embed:
        embeddings = embed_texts([c.text for c in chunks])
    store.add_chunks(did, chunks, embeddings)
    return {"id": did, "title": title, "doc_type": dtype,
            "pages": len(pages), "chunks": len(chunks),
            "embedded": embeddings is not None}


def _guess_type(stem: str) -> str:
    s = stem.lower()
    for t in ("employment", "nda", "lease", "vendor", "service", "ip", "procurement"):
        if t in s:
            return t.title() if t != "nda" else "NDA"
    return "General"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path)
    ap.add_argument("--file", type=Path)
    ap.add_argument("--no-embed", action="store_true")
    args = ap.parse_args()
    if os.environ.get("EMBEDDING_OFFLINE") == "1":
        args.no_embed = True
    store = Store()
    files = []
    if args.file:
        files = [args.file]
    elif args.dir:
        files = sorted(args.dir.glob("*.pdf"))
    else:
        ap.error("give --dir or --file")
    for f in files:
        try:
            r = ingest_file(store, f, do_embed=not args.no_embed)
            print(f"{f.name}: {r['pages']} pages, {r['chunks']} chunks, "
                  f"embedded={r['embedded']}")
        except Exception as e:  # noqa: BLE001 - report and continue with next file
            print(f"{f.name}: FAILED: {e}")
    n_docs, n_chunks = store.counts()
    print(f"Index now holds {n_docs} documents, {n_chunks} chunks "
          f"(backend: {__import__('db').backend()})")


if __name__ == "__main__":
    main()
