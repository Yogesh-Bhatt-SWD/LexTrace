package com.lextrace;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * LexTrace backend — retrieval-only legal document search.
 *
 * The working demo API is the Python service in ../ingestion (FastAPI).
 * This Spring Boot app mirrors the same REST surface
 * (GET /api/health, /api/documents, /api/search, /api/documents/{id}/pdf,
 * POST /api/upload) and is the production API layer to be wired up next:
 * it calls the Python ingestion/embeddings service for indexing and search,
 * and PostgreSQL + pgvector as the system of record.
 */
@SpringBootApplication
public class LexTraceApplication {
    public static void main(String[] args) {
        SpringApplication.run(LexTraceApplication.class, args);
    }
}
