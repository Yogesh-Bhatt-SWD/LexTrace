# LexTrace backend — Spring Boot (Java 21)

## Status: skeleton, NOT yet a working service

**Verified 2026-12-11 on this VM:** Temurin 21 JDK installs and runs
(`openjdk 21.0.13.1`), Maven 3.8.7 (apt) and 3.9.9 (tarball) are present,
but `mvn compile` **fails in this sandbox**: Maven cannot download the
Spring Boot parent POM from Maven Central. `curl` reaches
`repo.maven.apache.org` fine through the sandbox egress proxy, but Java
clients (Maven Wagon and native transports, even with proxy + auth system
properties) get `ClientProtocolException: The server failed to respond
with a valid HTTP response` / `SSLException: Unrecognized SSL message`.
Direct Java TCP is intercepted by the sandbox ("Other TCP connections is
turned off"). This is an environment/proxy limitation, not a code error —
on the user's laptop (or any normal network) `mvn compile` should work
unchanged. Until then, do **not** claim this backend compiles or runs.

The working demo API is the Python FastAPI service in `../ingestion`
(`uvicorn app:app --port 8000`). This directory holds the Spring Boot
skeleton that will become the production API layer:

- `pom.xml` — Spring Boot 3.3.5, Java 21, web + JDBC, PostgreSQL driver,
  pgvector client.
- `LexTraceApplication.java` — boot entry point.
- `SearchController.java` — mirrors the Python API contract
  (`GET /api/health`, `/api/search`, …). Its `/search` currently returns an
  explicit "not wired up yet" payload — it does **not** pretend to search.
- `application.properties` — reads `DATABASE_URL` / `DB_USERNAME` /
  `DB_PASSWORD` and `INGESTION_URL` from the environment. No secrets here.

## Next step (after the Python demo is verified)

1. Install Temurin 21 JDK (`java -version` must print 21).
2. `mvn -q compile` — then `mvn spring-boot:run`.
3. Wire `SearchService` to call the Python ingestion service
   (`${INGESTION_URL}/api/search`) and, later, pgvector directly.
4. The React frontend needs no changes — the contract is identical.

## Why the demo runs on Python first

PDF extraction, chunking and embeddings are Python-first in the RAG
ecosystem. The Python service owns ingestion/search; Spring Boot owns the
public API surface, auth (later) and the Postgres system of record. This
matches the PPT's "Spring Boot + small Python service" shape.
