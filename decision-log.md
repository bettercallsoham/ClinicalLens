# Decision log

| Decision | Status | Rationale |
| --- | --- | --- |
| [001 · Local PostgreSQL ingestion](PROJECT_STATUS.md#phase-2-ingestion-and-audit-trail) | Selected stack and approved Phase 2 scope | Use bounded Polars processing, local PostgreSQL storage, and transactional loading with sanitized lineage. |
| [002 · Versioned normalization](PROJECT_STATUS.md#phase-3-normalization-and-quality) | Phase 3 | Preserve ingestion snapshots and commit typed output and per-rule audit together. |
| [003 · Protected clinical snapshots](PROJECT_STATUS.md#phase-4-privacy-and-protected-snapshots) | Phase 4 | Capture keyed patient pseudonyms during ingestion and publish a restricted clinical projection. |
| [004 · Metformin and HbA1c cohort](PROJECT_STATUS.md#phase-5-research-cohort) | Phase 5 | Query a protected snapshot and report distinct patient counts with suppression. |
| [005 · Aggregate API and suppression](README.md#phase-6-aggregate-query-api) | Phase 6 | Expose fixed aggregate routes over a read-only protected snapshot. Uniformly refuse counts below 10 and document differencing. |
| [006 · Adversarial verification](README.md#phase-7-adversarial-checks) | Phase 7 | Reuse the pipeline audit tables and record aggregate refusals in a sanitized application log. |
| [007 · Date shifting and quality comparison](README.md#phase-8-bonus-verification) | Phase 8 | Use a full Gregorian cycle to preserve the age boundary and compare aggregate audit metrics across runs. |
| [008 · Research dashboard data boundary](README.md#phase-9-research-dashboard) | Phase 9 | Export operator aggregates locally and proxy live queries through the existing restricted API. |
| [009 · Local submission workflow](README.md#quick-start) | Phase 10 | Reuse the existing pipeline stages, keep the API snapshot pointer local, and package only source and submission material. |
| [010 · Synthetic hosted demo](README.md#vercel-synthetic-demo) | Approved follow-up | Keep the supplied CSVs and local PostgreSQL workflow on the developer machine. Publish only generated synthetic aggregates and protected synthetic rows to a separate Vercel and hosted PostgreSQL demo. |
