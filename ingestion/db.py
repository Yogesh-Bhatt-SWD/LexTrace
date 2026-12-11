"""Storage: local SQLite by default, PostgreSQL + pgvector when DATABASE_URL is set.

Same tables / same code path in both backends. SQLite stores embeddings as
float32 blobs and search runs in-process (fine for the 40–50 PDF demo).
Postgres uses a vector(384) column with an HNSW index; the extension must
already exist:  CREATE EXTENSION IF NOT EXISTS vector;
(Neon free tier: pgvector is available on every plan, including Free.)

DATABASE_URL comes from .env — never hard-code credentials here.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SQLITE_PATH = DATA_DIR / "lextrace.db"


def backend() -> str:
    return "postgres" if os.environ.get("DATABASE_URL") else "sqlite"


class Store:
    def __init__(self) -> None:
        self._pg = None
        if backend() == "postgres":
            import psycopg
            self._pg = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
            with self._pg.cursor() as cur:
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
                cur.execute("""CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, title TEXT, doc_type TEXT,
                    filename TEXT, pages INT, sha256 TEXT UNIQUE,
                    status TEXT, created_at TIMESTAMPTZ DEFAULT now())""")
                cur.execute("""CREATE TABLE IF NOT EXISTS chunks (
                    id SERIAL PRIMARY KEY, doc_id TEXT REFERENCES documents(id),
                    clause TEXT, clause_type TEXT, page INT, text TEXT,
                    parent_text TEXT, embedding vector(384))""")
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS chunks_emb_idx ON chunks "
                    "USING hnsw (embedding vector_cosine_ops)")
        else:
            self._db = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
            self._db.execute("""CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, title TEXT, doc_type TEXT,
                filename TEXT, pages INT, sha256 TEXT UNIQUE,
                status TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
            self._db.execute("""CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT,
                clause TEXT, clause_type TEXT, page INT, text TEXT,
                parent_text TEXT, embedding BLOB,
                FOREIGN KEY(doc_id) REFERENCES documents(id))""")
            self._db.commit()

    # -- documents ------------------------------------------------------
    def doc_id(self, sha256: str) -> str:
        return "doc_" + sha256[:12]

    def upsert_document(self, title, doc_type, filename, pages, sha256):
        did = self.doc_id(sha256)
        if self._pg:
            with self._pg.cursor() as cur:
                cur.execute(
                    "INSERT INTO documents (id,title,doc_type,filename,pages,sha256,status)"
                    " VALUES (%s,%s,%s,%s,%s,%s,'READY')"
                    " ON CONFLICT (sha256) DO UPDATE SET title=EXCLUDED.title,"
                    " pages=EXCLUDED.pages, status='READY' RETURNING id",
                    (did, title, doc_type, filename, pages, sha256))
                cur.execute("DELETE FROM chunks WHERE doc_id=%s", (did,))
        else:
            self._db.execute(
                "INSERT OR REPLACE INTO documents (id,title,doc_type,filename,pages,sha256,status)"
                " VALUES (?,?,?,?,?,?,'READY')", (did, title, doc_type, filename, pages, sha256))
            self._db.execute("DELETE FROM chunks WHERE doc_id=?", (did,))
            self._db.commit()
        return did

    def add_chunks(self, doc_id, chunks, embeddings: np.ndarray | None):
        if self._pg:
            with self._pg.cursor() as cur:
                for i, c in enumerate(chunks):
                    emb = None if embeddings is None else embeddings[i].tolist()
                    cur.execute(
                        "INSERT INTO chunks (doc_id,clause,clause_type,page,text,parent_text,embedding)"
                        " VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (doc_id, c.clause, c.clause_type, c.page, c.text, c.parent_text, emb))
        else:
            rows = []
            for i, c in enumerate(chunks):
                blob = None if embeddings is None else embeddings[i].astype(np.float32).tobytes()
                rows.append((doc_id, c.clause, c.clause_type, c.page, c.text, c.parent_text, blob))
            self._db.executemany(
                "INSERT INTO chunks (doc_id,clause,clause_type,page,text,parent_text,embedding)"
                " VALUES (?,?,?,?,?,?,?)", rows)
            self._db.commit()

    def list_documents(self):
        if self._pg:
            with self._pg.cursor() as cur:
                cur.execute("SELECT id,title,doc_type,filename,pages,status FROM documents ORDER BY title")
                return [dict(zip(("id", "title", "doc_type", "filename", "pages", "status"), r))
                        for r in cur.fetchall()]
        rows = self._db.execute(
            "SELECT id,title,doc_type,filename,pages,status FROM documents ORDER BY title").fetchall()
        return [dict(zip(("id", "title", "doc_type", "filename", "pages", "status"), r)) for r in rows]

    def get_document(self, doc_id):
        if self._pg:
            with self._pg.cursor() as cur:
                cur.execute("SELECT id,title,doc_type,filename,pages,status FROM documents WHERE id=%s", (doc_id,))
                r = cur.fetchone()
                if not r:
                    return None
                doc = dict(zip(("id", "title", "doc_type", "filename", "pages", "status"), r))
                cur.execute("SELECT DISTINCT clause, clause_type, MIN(page) AS p FROM chunks"
                            " WHERE doc_id=%s GROUP BY clause, clause_type ORDER BY p", (doc_id,))
                doc["clauses"] = [{"clause": c, "clause_type": t, "page": p} for c, t, p in cur.fetchall()]
                return doc
        r = self._db.execute(
            "SELECT id,title,doc_type,filename,pages,status FROM documents WHERE id=?", (doc_id,)).fetchone()
        if not r:
            return None
        doc = dict(zip(("id", "title", "doc_type", "filename", "pages", "status"), r))
        rows = self._db.execute(
            "SELECT DISTINCT clause, clause_type, MIN(page) FROM chunks"
            " WHERE doc_id=? GROUP BY clause, clause_type ORDER BY 3", (doc_id,)).fetchall()
        doc["clauses"] = [{"clause": c, "clause_type": t, "page": p} for c, t, p in rows]
        return doc

    def all_chunks(self):
        """All chunks with embeddings as a float32 matrix (SQLite path)."""
        if self._pg:
            with self._pg.cursor() as cur:
                cur.execute("SELECT id,doc_id,clause,clause_type,page,text,parent_text,embedding FROM chunks")
                out = []
                for r in cur.fetchall():
                    d = dict(zip(("id", "doc_id", "clause", "clause_type", "page", "text", "parent_text", "embedding"), r))
                    d["embedding"] = np.asarray(d["embedding"], dtype=np.float32) if d["embedding"] is not None else None
                    out.append(d)
                return out
        rows = self._db.execute(
            "SELECT id,doc_id,clause,clause_type,page,text,parent_text,embedding FROM chunks").fetchall()
        out = []
        for r in rows:
            d = dict(zip(("id", "doc_id", "clause", "clause_type", "page", "text", "parent_text", "embedding"), r))
            d["embedding"] = np.frombuffer(d["embedding"], dtype=np.float32) if d["embedding"] else None
            out.append(d)
        return out

    def counts(self):
        if self._pg:
            with self._pg.cursor() as cur:
                cur.execute("SELECT (SELECT COUNT(*) FROM documents), (SELECT COUNT(*) FROM chunks)")
                return cur.fetchone()
        return self._db.execute(
            "SELECT (SELECT COUNT(*) FROM documents), (SELECT COUNT(*) FROM chunks)").fetchone()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
