# LexTrace — Demo Runbook (for the 2026-12-12, 10:30 AM IST demo)

Verified working 2026-12-11 night: 40 sample PDFs (2,872 pages), 7,890
chunks, all embedded with BGE-small. Full end-to-end test passed
(`ingestion/test_e2e.py`).

## Start the demo (2 terminals, in this repo folder)

```bash
# Terminal 1 — API (from the repo root)
cd ingestion
../.venv/bin/uvicorn app:app --port 8000
# wait for: Application startup complete. Then check:
#   curl http://localhost:8000/api/health
#   -> {"status":"ok","documents":40,"chunks":7890,...}

# Terminal 2 — Frontend
cd frontend
npm run dev
# open http://localhost:5173
```

First search after starting takes ~2–5 s (the embedding model loads);
later searches take ~0.3–1.5 s.

## Demo script (3 minutes)

1. **The problem:** "40 contracts, ~2,900 pages. Finding one clause by hand
   takes hours." Show the home screen (40 documents indexed).
2. **Search:** type `landlord terminates lease if rent is unpaid`
   → top result: **Lease Agreement — LEA-2026-003, Clause 6 — Termination,
   page 36**. (The clause sits on page 36 of a 57-page lease.)
3. **Exact page:** click **Open p. 36** → the original PDF opens on page 36
   with the passage shown. Point out: no generated answer — this is the
   original contract text.
4. **The hero:** search `Goods that fail inspection on two consecutive
   deliveries` → **Procurement Agreement — PRO-2026-021, Clause 5,
   page 108 of 188**. A human would have to read 108 pages to find it.
5. **No-results:** search `zxqvkjwobble` → clean "No clause matched" state.
6. **Upload (optional):** upload any PDF from the Upload box — it is
   indexed and searchable within seconds; uploading the same file again
   shows "Already indexed" instead of a duplicate.

## If something goes wrong

- API not responding: check Terminal 1; restart with the command above.
- `documents` is not 40: run `../.venv/bin/python ingest.py --dir ../samples`
  from `ingestion/` (takes ~20 min for the full set on this VM — do NOT
  re-run it right before the demo; the index in `data/lextrace.db` is
  already built and persists).
- Frontend blank: hard-refresh; check Terminal 2 for errors.
- First search slow: that is the embedding model loading — normal, ~2–5 s.

## What is NOT in this demo (say it if asked)

Spring Boot backend (skeleton in `backend/`, not compiled in this sandbox
— see `backend/README.md`), Neon Postgres (SQLite is used locally;
`DATABASE_URL` switches to Postgres + pgvector), Kafka/Redis/auth/
multi-tenant/versioning (deferred to Sem 8). Search accuracy tuning is
also Sem 8 work — the demo proves the end-to-end flow works.
