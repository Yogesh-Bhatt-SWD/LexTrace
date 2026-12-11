package com.lextrace;

import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * Retrieval-only search endpoints. Mirrors the Python service contract
 * (ingestion/app.py) so the React frontend works unchanged.
 *
 * NOTE: this controller is a skeleton — it returns an explicit
 * "not yet wired" response until the Python-service client and the
 * pgvector repository are connected. It is NOT a working endpoint yet;
 * see backend/README.md. The demo runs on the Python service.
 */
@RestController
@RequestMapping("/api")
public class SearchController {

    @GetMapping("/health")
    public Map<String, Object> health() {
        return Map.of(
                "status", "spring-boot-skeleton",
                "note", "Demo API runs on the Python service (ingestion/app.py). "
                        + "Wire SearchService to the Python ingestion service to activate this layer.");
    }

    @GetMapping("/search")
    public Map<String, Object> search(
            @RequestParam String q,
            @RequestParam(required = false) String doc_type,
            @RequestParam(required = false) String clause_type,
            @RequestParam(defaultValue = "10") int limit) {
        // TODO: delegate to SearchService -> Python ingestion service / pgvector.
        // Retrieval-only contract: return verbatim passages with
        // document_id, document_title, clause, page, score — never a generated answer.
        return Map.of("query", q, "count", 0, "results", List.of(),
                "error", "Spring Boot search is not wired up yet; use the Python service on port 8000.");
    }
}
