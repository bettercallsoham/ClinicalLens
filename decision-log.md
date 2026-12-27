# Decision log

| Decision | Status | Rationale |
| --- | --- | --- |
| [001 · Local PostgreSQL ingestion](docs/adr/001-local-postgresql-ingestion.md) | Selected stack and approved Phase 2 scope | Use bounded Polars processing, local PostgreSQL storage, and transactional loading with sanitized lineage. |
| [002 · Versioned normalization](docs/adr/002-versioned-normalization.md) | Phase 3 | Preserve ingestion snapshots and commit typed output and per-rule audit together. |
| [003 · Protected clinical snapshots](docs/adr/003-protected-clinical-snapshots.md) | Phase 4 | Capture keyed patient pseudonyms during ingestion and publish a restricted clinical projection. |
| [004 · Metformin and HbA1c cohort](docs/adr/004-metformin-hba1c-cohort.md) | Phase 5 | Query a protected snapshot and report distinct patient counts with suppression. |
| [005 · Aggregate API and suppression](README.md#phase-6-aggregate-query-api) | Phase 6 | Expose fixed aggregate routes over a read-only protected snapshot. Uniformly refuse counts below 10 and document differencing. |
| [006 · Adversarial verification](README.md#phase-7-adversarial-checks) | Phase 7 | Reuse the pipeline audit tables and record aggregate refusals in a sanitized application log. |
| [007 · Date shifting and quality comparison](README.md#phase-8-bonus-verification) | Phase 8 | Use a full Gregorian cycle to preserve the age boundary and compare aggregate audit metrics across runs. |
