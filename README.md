# LexTrace — Retrieval-only Legal Document Search (Prototype)

> **Retrieve evidence — never replace the contract.** LexTrace searches legal
> contracts and shows the exact source page for the user to read. It never
> generates or rewrites legal answers.

Sem 7 major-project prototype (working demo first; accuracy improvements in
Sem 8). Built from the 37-slide deck *Legal Contract Intelligence & Vector
Search Platform* — this prototype is the first slice: **40–50 PDFs**.

## What it does (end to end)

1. **Upload** a PDF (or generate the bundled sample set).
2. **Index** — page-by-page text extraction, legal-structure-aware
   clause chunking (Article → Section → Clause, parent/child), local
   embeddings, stored with document / clause / page references.
3. **Search** in natural language — dense vector search (pgvector-style,
   cosine) + BM25 lexical search, merged with Reciprocal Rank Fusion.
4. **Exact page view** — every result shows document, clause, page number
   and the highlighted passage; clicking it opens the original PDF on that
   exact page. No generated answer anywhere.

## What it deliberately does NOT do (deferred)

Kafka, Redis, OAuth2/RBAC / multi-tenant, contract versioning, evidence
graph, inconsistency / renewal detection, company-contract sync, admin
portal. Those are in the full PPT goal and are Sem 8 / later work.

## Stack

| Layer | Prototype | Full goal (later) |
|---|---|---|
| Backend API | Python FastAPI service (`ingestion/`) — working now | Java 21 + Spring Boot (`backend/`) — skeleton included, see below |
| Frontend | React + Vite (`frontend/`) | React 18 + TypeScript |
| Metadata + vectors | SQLite (local fallback, zero setup) or PostgreSQL + pgvector (Neon free tier) via `DATABASE_URL` | PostgreSQL + pgvector (RDS / Neon) |
| Document storage | Local `uploads/` folder | Amazon S3 (private bucket + presigned URLs) |
| Embeddings | Local, free: `BAAI/bge-small-en-v1.5` via FastEmbed (384-dim, CPU-friendly). Fallback: `all-MiniLM-L6-v2`. No paid APIs, no API keys. | Same, or a larger local model |

### Why a Python service now, and where Spring Boot fits

Most RAG tooling (PDF parsing, embeddings) is Python-first, so ingestion
and search run in a small Python service. The Spring Boot backend is the
planned production API layer; its skeleton (`backend/`, Maven, Java 21) is
in this repo and mirrors the same REST endpoints. **Status: see
`backend/README.md` for what is verified working vs. still to wire up.**
The Python service is the working demo path — nothing here pretends the
Spring Boot app is running when it is not.

## Project layout

```
lextrace/
├── README.md                 # this file
├── .env.example              # copy to .env — NO secrets in git, ever
├── backend/                  # Spring Boot skeleton (Java 21)
├── ingestion/                # Python service: PDF gen, ingest, search API
│   ├── app.py                # FastAPI: upload / search / documents / PDF serve
│   ├── chunk.py              # clause-aware parent/child chunking
│   ├── embed.py              # local embeddings (FastEmbed, BGE-small)
│   ├── ingest.py             # PDF extraction + indexing (CLI + library)
│   ├── pdfgen.py             # sample-PDF generator (40–50 dummy contracts)
│   ├── db.py                 # SQLite fallback + Postgres/pgvector backend
│   ├── search.py             # dense + BM25 + RRF fusion
│   └── requirements.txt
├── frontend/                 # React (Vite) — search home / results / PDF viewer
├── uploads/                  # uploaded PDFs (local stand-in for S3; git-ignored)
├── samples/                  # generated sample PDFs (git-ignored; regenerate)
└── data/                     # SQLite DB + index (git-ignored)
```

## Quick start (local, no AWS, no credentials)

Prerequisites (laptop): Java 21 JDK (only for the Spring Boot skeleton),
Node.js 20+, Python 3.11/3.12, Git. ~10 GB free disk.

```bash
# 1. Python service
cd ingestion
python3 -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt
cp ../.env.example ../.env        # edit only if you use Postgres (see below)

# 2. Generate the small proof set first (5 PDFs, incl. one 100+ page hero)
../.venv/bin/python pdfgen.py --count 5 --out ../samples
#    then scale to the full demo set (40 PDFs, ~3000 pages — takes a few minutes)
../.venv/bin/python pdfgen.py --count 40 --out ../samples

# 3. Ingest (extract, chunk, embed, index)
../.venv/bin/python ingest.py --dir ../samples

# 4. Run the API
../.venv/bin/uvicorn app:app --port 8000
#    API docs: http://localhost:8000/docs

# 5. Frontend (separate terminal)
cd ../frontend
npm install
npm run dev        # http://localhost:5173
```

The API also serves the built frontend in production mode; for the demo,
`npm run dev` with the Vite proxy (`/api` → `localhost:8000`) is enough.

## Database — two paths

### A. Local (default, no credentials needed)

SQLite at `data/lextrace.db`. Embeddings are stored as float32 blobs and
searched with cosine similarity in-process; BM25 runs over the same chunks.
This is the path the demo is tested on. It works with zero setup.

### B. PostgreSQL + pgvector (Neon free tier — what the user will create)

1. Create a free project at https://neon.tech (no card), pick the region
   closest to India.
2. In the Neon SQL Editor run: `CREATE EXTENSION IF NOT EXISTS vector;`
3. Put the connection string in `.env` (never in chat, never in git):

```
DATABASE_URL=postgresql://user:password@ep-xxx.region.aws.neon.tech/neondb?sslmode=require
```

4. Restart the service — `db.py` switches to the Postgres backend
   (`vector(384)` column, HNSW index) when `DATABASE_URL` is set.
   The schema, chunking and search code are shared; only the store changes.

> **Neon cold-start warning:** free compute scales to zero after ~5 min
> idle, so run one search before a demo/viva to warm the DB up, or the
> first search will be slow.

## Sample documents

Generated by `ingestion/pdfgen.py` — dummy contracts only, every page
marked **"SAMPLE — Dummy Data"**, no real company or person names.
Types: Employment, NDA, Lease, Vendor/Supplier, Service/MSA, IP,
Procurement. A few hero PDFs are 150–200 pages, the rest 50–80 pages;
key clauses are deliberately buried mid-document (e.g. page 147 of 180),
so the demo shows why manual search is slow. `pdfgen.py` also writes
`samples/manifest.json` recording each key clause's exact page, so tests
can verify search returns the right page. Generated PDFs are not committed
to git — regenerate them with one command (see Quick start).

## API (Python service)

| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/health` | `{"status": "ok", "documents": N, "chunks": M, "embedding_model": ...}` |
| `GET` | `/api/documents` | List indexed documents (title, type, pages, status) |
| `POST` | `/api/upload` | Upload a PDF (multipart `file`); dedupes by SHA-256, then indexes it |
| `POST` | `/api/ingest` | Index every PDF in `samples/` / `uploads/` |
| `GET` | `/api/search?q=...&doc_type=&clause_type=&limit=10` | Hybrid search; each hit: `document_id, document_title, clause, page, score, passage` |
| `GET` | `/api/documents/{id}` | Document detail + clause table of contents |
| `GET` | `/api/documents/{id}/pdf` | The original PDF (served so the viewer can open `#page=N`) |

## End-to-end test checklist

See `../files/demo-prep-2026-12-10.md`. The automated version is
`ingestion/test_e2e.py` (run after the API is up):

- upload 5 PDFs → all succeed and listed
- search a phrase known to be on a specific page → that document + page is
  the top result, with clause + page shown
- click the result → the exact page opens, not just the document
- search a phrase that is nowhere → clean "no results", no crash
- upload a duplicate file → handled gracefully, no duplicate breakage
- refresh mid-search → search still works

## GitHub

Repo: https://github.com/Yogesh-Bhatt-SWD/LexTrace — the same repo is
reused. Its old code was cleared first; prototype code is pushed
**incrementally, step by step after each update** — never one big dump at
the end. GitHub is not connected in this workspace yet, so pushing is
pending that connection; until then work is committed locally in git and
each commit is a pushable step.

## Running on the user's laptop (Asus VivoBook, 11th-gen i3)

CPU-only throughout. BGE-small is ~130 MB and runs on CPU; ingestion of
the full 40-PDF set takes a few minutes once, search stays fast after
that. Do not install Docker for the prototype (heavy on an i3) — use the
Neon cloud DB instead.
