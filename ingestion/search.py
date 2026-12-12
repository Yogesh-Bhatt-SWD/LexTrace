"""Hybrid search: dense cosine + BM25 lexical, merged with RRF.

PPT pipeline, demo scale: dense top-100 + BM25 top-100 -> RRF -> top-N.
No generated answers: hits are verbatim passages with doc / clause / page.
"""
from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

TOKEN_RE = re.compile(r"[a-z0-9]+")
RRF_K = 60

# Natural-language questions contain many common words ("what is the...",
# "can the ... if ..."). Those words appear in almost every contract, so
# they must not count as a match — otherwise a question about something
# that is NOT in the documents would still return random clauses instead
# of "nothing found".
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "can", "could", "shall", "should", "will", "would", "may", "might",
    "do", "does", "did", "done", "have", "has", "had", "having",
    "i", "me", "my", "we", "our", "you", "your", "he", "she", "it", "its",
    "they", "them", "their", "this", "that", "these", "those",
    "in", "on", "at", "to", "from", "by", "for", "of", "with", "without",
    "and", "or", "but", "if", "then", "than", "so", "as", "into", "about",
    "any", "all", "each", "other", "such", "only", "also", "not", "no",
    "please", "tell", "show", "find", "give", "get",
}


def _tokens(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


# A normal person may not know the legal term: they say "rentier",
# "kirayedaar" or "person living in the house" where the contract says
# "Lessee". Semantic (dense) search handles much of this by meaning;
# this small synonym map also expands the keyword side so the same
# clause is found even when the exact legal word was not used.
SYNONYMS = {
    "rentier": ["lessee", "tenant", "rent", "lease", "unpaid", "terminate"],
    "tenant": ["lessee", "lease", "rent"],
    "kirayedaar": ["lessee", "tenant", "rent", "lease"],
    "kiraya": ["rent", "lease"],
    "landlord": ["lessor", "lease", "rent"],
    "malik": ["lessor", "owner", "lease"],
    "owner": ["lessor", "lease"],
    "house": ["premises", "lease"],
    "ghar": ["premises", "lease"],
    "unpaid": ["rent", "terminate", "termination"],
    "pay": ["rent", "unpaid", "payment"],
    "giving": ["pay", "rent", "unpaid"],
    "money": ["rent", "payment"],
    "living": ["premises", "lessee", "lease"],
    "person": ["lessee", "employee"],
    "naukri": ["employment", "employee"],
    "job": ["employment", "employee", "termination"],
    "fired": ["terminate", "termination", "employment"],
    "nikala": ["terminate", "termination", "employment"],
    "resign": ["terminate", "termination", "notice"],
    "salary": ["compensation", "employment"],
    "tankhwah": ["compensation", "salary", "employment"],
    "zameen": ["land", "premises", "lease"],
    "secret": ["confidential", "confidentiality", "trade"],
    "raaz": ["confidential", "confidentiality"],
    "supplier": ["vendor", "procurement", "goods"],
    "samaan": ["goods", "delivery", "inspection"],
    "kharab": ["defect", "fail", "inspection", "reject"],
    "renew": ["renewal", "automatically"],
    "badhao": ["renewal", "extension"],
}


def _query_tokens(text: str) -> list[str]:
    """Content words of a natural-language query (stopwords removed,
    common synonyms expanded to the legal terms used in contracts)."""
    tokens = [t for t in _tokens(text) if t not in STOPWORDS and len(t) > 2]
    expanded = list(tokens)
    for t in tokens:
        expanded.extend(SYNONYMS.get(t, []))
    return expanded


def _bm25(chunks, query_tokens, k1=1.5, b=0.75):
    docs = [_tokens(c["text"]) for c in chunks]
    n = len(docs)
    if n == 0:
        return []
    avgdl = sum(len(d) for d in docs) / n
    df = Counter()
    for d in docs:
        for t in set(d):
            df[t] += 1
    scores = []
    for i, d in enumerate(docs):
        tf = Counter(d)
        s = 0.0
        for q in query_tokens:
            if q not in tf:
                continue
            idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
            s += idf * (tf[q] * (k1 + 1)) / (tf[q] + k1 * (1 - b + b * len(d) / avgdl))
        scores.append((i, s))
    return sorted(scores, key=lambda x: -x[1])


def _snippet(text: str, query_tokens: list[str], width: int = 55) -> str:
    words = text.split()
    low = [w.lower().strip(".,;:()\"'") for w in words]
    pos = next((i for i, w in enumerate(low) if w in query_tokens), 0)
    start = max(0, pos - width // 2)
    return " ".join(words[start:start + width])


def search(store, query: str, query_vec: np.ndarray | None,
           doc_type: str | None = None, clause_type: str | None = None,
           limit: int = 10) -> list[dict]:
    chunks = store.all_chunks()
    docs_by_id = {d["id"]: d for d in store.list_documents()}
    if doc_type:
        chunks = [c for c in chunks if docs_by_id.get(c["doc_id"], {}).get("doc_type") == doc_type]
    if clause_type:
        chunks = [c for c in chunks if c["clause_type"].lower() == clause_type.lower()]
    if not chunks:
        return []
    qtokens = _query_tokens(query)
    # BM25 ranking (index positions into `chunks`).
    bm25_rank = {idx: r for r, (idx, s) in enumerate(_bm25(chunks, qtokens)[:100]) if s > 0}
    # Dense ranking. Cosine similarity is always defined, so a nonsense
    # query would otherwise still "rank" every chunk — require a minimum
    # similarity so unrelated queries return no results. Measured on this
    # corpus (BGE-small-en-v1.5): unrelated text scores ~0.50-0.57 (high
    # baseline — embeddings are anisotropic), a real match scores
    # ~0.65-0.75. The 0.65 cut-off is a demo-scale heuristic, not a
    # universal constant; Sem 8 tuning should replace it with a proper
    # reranker / calibrated threshold.
    dense_rank: dict[int, int] = {}
    if query_vec is not None:
        scored = []
        for i, c in enumerate(chunks):
            emb = c.get("embedding")
            if emb is None:
                continue
            sim = float(np.dot(emb, query_vec))
            if sim >= 0.65:
                scored.append((i, sim))
        for r, (i, _) in enumerate(sorted(scored, key=lambda x: -x[1])[:100]):
            dense_rank[i] = r
    # RRF fusion.
    fused: dict[int, float] = {}
    for i in set(bm25_rank) | set(dense_rank):
        s = 0.0
        if i in bm25_rank:
            s += 1.0 / (RRF_K + bm25_rank[i] + 1)
        if i in dense_rank:
            s += 1.0 / (RRF_K + dense_rank[i] + 1)
        fused[i] = s
    docs = docs_by_id
    hits = []
    for i, score in sorted(fused.items(), key=lambda x: -x[1])[:limit]:
        c = chunks[i]
        d = docs.get(c["doc_id"], {})
        hits.append({
            "document_id": c["doc_id"],
            "document_title": d.get("title", c["doc_id"]),
            "doc_type": d.get("doc_type"),
            "clause": c["clause"],
            "clause_type": c["clause_type"],
            "page": c["page"],
            "score": round(score, 4),
            "passage": _snippet(c["text"], qtokens),
            "parent_text": c["parent_text"][:2000],
        })
    return hits
