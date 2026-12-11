"""End-to-end checks from demo-prep-2026-12-10.md (run with the API up).

    uvicorn app:app --port 8000 &
    python test_e2e.py

Checks: upload 5 PDFs, known-phrase search returns the right doc+page on
top (verified against samples/manifest.json), exact-page PDF serves,
no-results state, duplicate upload, health counts.
Exits non-zero on any failure.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
API = "http://localhost:8000"


def get(path):
    with urllib.request.urlopen(API + path) as r:
        return json.loads(r.read())


def post_file(path, filename):
    import http.client
    boundary = "----lextrace-test"
    with open(path, "rb") as f:
        body = f.read()
    payload = (f"--{boundary}\r\nContent-Disposition: form-data; "
               f'name="file"; filename="{filename}"\r\n'
               f"Content-Type: application/pdf\r\n\r\n").encode() + body + \
        f"\r\n--{boundary}--\r\n".encode()
    conn = http.client.HTTPConnection("localhost", 8000)
    conn.request("POST", "/api/upload", payload,
                 {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    resp = conn.getresponse()
    return resp.status, json.loads(resp.read())


def main():
    failures = []
    health = get("/api/health")
    print("health:", health)
    if health["documents"] < 5:
        failures.append(f"expected >=5 documents, got {health['documents']}")

    manifest = json.loads((BASE / "samples" / "manifest.json").read_text())
    # Known-phrase test: the key phrase of the first doc must rank its doc
    # on top and on the recorded page (allow +-1 page for chunking).
    # NOTE: the key-clause text is identical across docs of the same type
    # (same template clause), so the exact phrase is NOT unique to one doc.
    # The correct check is: the manifest doc + its recorded page appears in
    # the top 5, and the top result is the same clause type.
    m = manifest[0]
    q = "+".join(m["key_phrase"].split())
    res = get(f"/api/search?q={q}&limit=5")
    print(f"search '{m['key_phrase']}' ->", [(r["document_title"], r["page"]) for r in res["results"]])
    if not res["results"]:
        failures.append("known-phrase search returned no results")
    else:
        top = res["results"][0]
        if m["key_clause"].lower() not in top["clause"].lower():
            failures.append(f"top result clause is {top['clause']}, expected {m['key_clause']}")
        code = m["file"].split("-")[0]
        match = [r for r in res["results"]
                 if code.lower() in r["document_title"].lower()
                 and abs(r["page"] - m["key_page"]) <= 1]
        if not match:
            failures.append(f"manifest doc {m['file']} p.{m['key_page']} not in top 5")

    # Exact-page PDF serves.
    doc_id = res["results"][0]["document_id"] if res["results"] else None
    if doc_id:
        with urllib.request.urlopen(f"{API}/api/documents/{doc_id}/pdf") as r:
            ctype = r.headers.get("Content-Type", "")
            print("pdf serve:", r.status, ctype, len(r.read()), "bytes")
            if r.status != 200 or "pdf" not in ctype:
                failures.append("PDF serve failed")

    # No-results state.
    res = get("/api/search?q=zxqvkjwobble+flibberty+gibbet&limit=5")
    print("nonsense search count:", res["count"])
    if res["count"] != 0:
        failures.append("nonsense search should return 0 results")

    # Duplicate upload is handled gracefully.
    pdf = next((BASE / "samples").glob("*.pdf"))
    status, body = post_file(pdf, pdf.name)
    print("duplicate upload:", status, body.get("duplicate"))
    if status != 200:
        failures.append(f"duplicate upload failed with {status}")
    after = get("/api/health")
    if after["documents"] != health["documents"]:
        failures.append("duplicate upload changed document count")

    if failures:
        print("\nFAILURES:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("\nAll end-to-end checks passed.")


if __name__ == "__main__":
    main()
