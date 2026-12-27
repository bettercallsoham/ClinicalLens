# Decision log

| Decision | Status | Rationale |
| --- | --- | --- |
| [001 · Local PostgreSQL ingestion](docs/adr/001-local-postgresql-ingestion.md) | Selected stack and approved Phase 2 scope | Use bounded Polars processing, local PostgreSQL storage, and transactional loading with sanitized lineage. |
| [002 · Versioned normalization](docs/adr/002-versioned-normalization.md) | Phase 3 | Preserve ingestion snapshots and commit typed output and per-rule audit together. |
