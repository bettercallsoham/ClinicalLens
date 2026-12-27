# ADR 001 · Local PostgreSQL ingestion

## Context

The user selected Polars and PostgreSQL and approved moving into Phase 2. The fixture includes roughly 1.48 million observations. The PRD requires row accountability, predictable memory use, and local handling of the source data.

## Alternatives considered

- **DuckDB snapshot.** This would reduce local setup and suit analytic scans. PostgreSQL is the user's selected persistent store and gives later API phases a database service with explicit user permissions.
- **Direct PostgreSQL CSV import.** This is fast and simple on well-formed files. Importing the raw source fields would store direct identifiers and would make exact record-level rejection handling harder.
- **Stream CSV records, validate batches in Polars, and write with PostgreSQL `COPY`.** This gives control over projection and disposition while retaining batch throughput. It adds client-side framing and a Python memory budget for each batch and the patient lookup.

## Implementation

Use the third approach. Each source record in a completed run is represented by a loaded table row or one sanitized rejection. Run data and reconciliation counts commit together. An unrecoverable source error preserves a sanitized failed-run entry after rollback. Repeated loads receive new run IDs, so completed runs are independently inspectable. PostgreSQL storage and write-ahead logs grow with each retained run.

Phase 2 validates structural CSV issues, patient-key and code presence, and patient relationships. The first structurally valid patient record for a key is used, and later rows with that key are audited as rejections. Dates, units, clinical value types, and clinical duplicate rules carry forward to Phase 3. Phase 4 defines stable research pseudonyms. Phase 2 uses run-local patient keys and opaque encounter and payer handles.

## Open items

Set batch defaults after measuring the supplied data. Set a retention policy before using the ingestion store for ongoing runs. Clinical field handling and stable pseudonym policies require separate decisions at their phase gates.
