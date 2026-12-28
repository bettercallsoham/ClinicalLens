# ClinicalLens project status

## Phase 0 completed

- Read `PRD.md` and reviewed both pages of the hackathon brief.
- Inspected the workspace and profiled all 1,891,032 CSV records locally. The four file counts match the brief, patient keys are unique, and every clinical row resolves to a supplied patient.
- Found 1,249 excess observations matching all parsed fields, 66 additional medication rows sharing patient, encounter, start, stop and code with another row, 70 medication stop dates earlier than start dates, and five numeric observation codes with multiple unit labels. These findings inform the proposed validation rules.
- Confirmed the required source coding. Type 2 diabetes is SNOMED `44054006`, the supplied metformin formulation uses RxNorm `860975`, and all observations with LOINC `4548-4` are numeric and use `%`.
- At the start of Phase 0 the workspace contained only the instructions and reference files.

## Selected technology stack

| Layer | Technology |
| --- | --- |
| Language | Python |
| Data processing | Polars |
| Storage | PostgreSQL |
| API | FastAPI + Pydantic |
| Frontend | Next.js + TypeScript |
| Styling | Tailwind CSS + shadcn/ui |
| Charts | Apache ECharts |
| Testing | pytest |
| Code quality | Ruff |
| Dependency management | uv |
| Containerization | Docker |
| Deployment | Vercel frontend + persistent backend hosting |
| Version control | Git + GitHub |

Phase 1 uses Python 3.13 and a uv-managed package. The ingestion dependency group includes Polars and Psycopg 3 for PostgreSQL. The API group includes FastAPI, Pydantic, and Uvicorn. The hosting plan is for application code and authorized aggregate outputs. The source dataset stays local and is excluded from version control and Python distributions.

## Phase 1 foundation

- Added packaging metadata, a CLI entry point, pytest and Ruff configuration, and setup instructions.
- The CLI accepts `--data-dir` or `CLINICAFLOW_DATA_DIR` and checks for the four expected filenames. CLI options override environment variables. Logs and errors use fixed messages and expected filenames.
- Added Git ignore rules for datasets, local credentials, databases, and generated artifacts. Python distributions use explicit inclusion rules.

## Verification

- Phase 0 verification consisted of the local CSV profile and visual review of the brief.
- All seven pytest tests passed with Python 3.13.5 and pytest 8.4.2.
- The CLI passed the supplied-folder check and eight subprocess checks with temporary inputs. The subprocess checks covered configuration precedence, spaces in paths, missing inputs, and privacy-safe errors.
- Git ignore verification passed for nine excluded paths and four included paths.
- Built and inspected the wheel and source distribution with Hatchling. Both matched the source allowlist, and the wheel's CLI entry point passed the supplied-folder check.
- The initial uv and Ruff downloads timed out. Phase 10 closed this verification gap.

## Phase 2 ingestion and audit trail

- Added opt-in local PostgreSQL ingestion with bounded CSV framing, Polars validation, COPY writes, and a transaction for each run. The filename-only CLI check remains the default.
- Added per-file counts, safe rejection reasons, source record ordinals, and run-scoped clinical tables. An unrecoverable source framing or header error rolls back the load and records a sanitized failure.
- Direct patient identifiers, names, and addresses stay out of the database. The local store retains clinical values for later phases. The first structurally valid row for a patient key is accepted, and later rows with that key are rejected and audited.
- Recorded implementation trade-offs and unresolved policies in the decision log and ADR 001.

### Phase 2 verification

- Pytest ran 14 tests successfully and skipped three that require Polars. The official Windows Polars wheel download timed out.
- The CSV reader framed all 1,891,032 supplied records in 18.30 seconds, with zero structural rejections and a maximum of 10,000 records per batch. This time covers CSV framing only.
- A disposable PostgreSQL 17 smoke test verified schema creation, COPY, deferred audit linkage, the patient foreign key, and the file-count reconciliation constraint.
- A separate Psycopg test verified COPY preserved multiline text and that an invalid foreign key rolled back earlier writes in the same transaction.
- Built and inspected the wheel and source distribution. Both include the SQL schema and exclude the dataset.

## Phase 3 normalization and quality

- Added normalization of a completed ingestion run into typed PostgreSQL tables, with immutable ingestion data and one output per source run and rule version.
- Added calendar-day parsing, generic drug ingredients, decimal and integer validation, code-specific lab units, missing-value handling, exact duplicate removal, and patient relationship checks.
- Added file reconciliation and sanitized rule counts. ADR 002 documents the reason and downstream effect for each rule.
- Verified with 24 passing tests, including the Phase 3 PostgreSQL integration test on synthetic data. An initial test caught an unknown drug pack being treated as a generic name, which was fixed and retested. Three Phase 2 tests remain skipped because Polars is unavailable.
- Verified the wheel contains both SQL schemas and excludes datasets. Normalization of the full supplied fixture remains pending a verified Phase 2 load.

## Phase 4 privacy and protected snapshots

- Added HMAC-SHA-256 patient pseudonyms scoped to a dataset. Ingestion captures a separate mapping from run-local keys to pseudonyms when both identity settings are supplied. Publication never re-reads source IDs.
- Added idempotent publication from a completed normalization run. The restricted snapshot retains cohort dates, coded clinical data, numeric lab values in approved units, and a metformin ingredient flag. It excludes source row numbers, encounter and payer handles, financial fields, and free text.
- Verified with 29 passing tests, including PostgreSQL checks for stability after source row reordering, restricted schema grants, projection, and refusal of missing or incomplete mappings. Three Phase 2 tests still skip because Polars is unavailable.
- Older runs require re-ingestion with the identity key and scope. The protected snapshot remains local and pseudonymized. The full supplied fixture remains unverified.

## Phase 5 research cohort

- Added the read-only metformin and HbA1c cohort query and the --cohort command. It reports distinct-patient counts after each predicate and suppresses counts below 10.
- The supplied fixture yielded **66 qualifying patients**. Both leap-day birthday conventions gave the same result. The stages were 3,539 patients, 382 with type 2 diabetes, 215 with dated metformin use, 215 aged 18 or older at first use, and 206 with a later HbA1c.
- An independent CSV calculation agreed at every stage with PostgreSQL on a separately prepared protected test snapshot. This verifies the cohort logic on the supplied fixture. The normal Polars ingestion-to-publication path still awaits full-fixture verification.
- PostgreSQL suite result: 49 passed, 3 skipped. The three skipped tests are from Phase 2 and require Polars. ADR 004 records the exact predicates and leap-day handling.

## Phase 6 privacy-preserving Query API

- Added local FastAPI endpoints for diagnosis, drug, and numeric lab counts. They query one configured protected snapshot in read-only transactions without requesting patient rows.
- PostgreSQL collapses duplicate matches and withholds values below 10. The API returns an identical HTTP 403 for counts of 0 through 9, sanitizes validation errors, disables request access logging on its local runner, and sends no-store response headers.
- Verified 59 passing tests, including real HTTP requests, distinct-patient counts, a least-privilege PostgreSQL role, snapshot isolation, and the 9-to-10 release boundary. Three Phase 2 tests still skip because Polars is unavailable.
- Setup, example requests, and differencing limits are documented in the root README. Phase notes continue in the existing root Markdown files.

## Phase 7 adversarial testing

- Verified the wrong HbA1c unit and impossible-date cases through PostgreSQL normalization, protected publication, and the cohort query. The audit identifies the affected file, record, field, and rule.
- Verified that the ingestion-table foreign key rejects an unknown patient and that the normalization orphan guard records a sanitized rejection.
- A live one-patient lab query returned HTTP 403 and produced a refusal event with the query category and fixed reason. The response and event withheld the count and request values.
- Full suite: 63 passed and 3 skipped. The skipped Phase 2 checks include the CSV-level unknown-patient test. The resumed Polars download timed out again.
- The root README contains the reproducible adversarial test command and expected outcomes.

## Phase 8 bonus engineering

- Added deterministic per-patient Gregorian shifts across all four CSVs. The utility preserves written time suffixes and calendar intervals, writes a separate owner-restricted copy, and can verify all cohort counts through the full local pipeline.
- Added the local quality comparison report for file reconciliation and affected-row counts by stage, file, and audit rule.
- Verified 2,265,829 shifted date values. Both full PostgreSQL pipeline runs ingested 1,891,032 records with zero ingestion rejections. Both reached 66 qualifying patients under both leap-day conventions and agreed at every intermediate cohort stage. All 35 quality metrics matched.
- Independent CSV and PostgreSQL cohort cross-checks corroborated the result. Polars 1.30.0 ran successfully, and the full suite passed all 70 tests with no skips. The two output-safety tests also passed after restricting shifted folder permissions.
- Usage and the Gregorian-cycle rationale are in the root README.

## Phase 9 frontend and demo

- Added a responsive Next.js and TypeScript dashboard with Tailwind, shadcn-style controls, and an ECharts cohort chart. It shows committed pipeline progress, file reconciliation, audit-rule counts, protected cohort results, live aggregate queries, adversarial outcomes, and date-shift verification.
- Added a local PostgreSQL report exporter that emits aggregate fields and allowlisted test statuses. The browser reads only the displayed aggregate data, and the Next.js query route forwards requests to the existing loopback FastAPI. Both servers are local by default.
- Verified 73 Python tests and the Next.js production build. Headless Chrome verified the visualization, a released count, a suppressed query, sanitized validation errors, and desktop and mobile layout. The first mobile check caught overflow, which was corrected and retested.
- Reprocessed both versions of the supplied fixture and exported the ignored local report at artifacts/dashboard.json. The production page rendered 66 qualifying patients, 1,891,032 input records, four passing adversarial outcomes, and 35 matched quality metrics.
- Setup and demo instructions are in the root README.

## Phase 10 final verification and submission

- Added the one-command local pipeline and snapshot selection for the API. The pipeline exports its aggregate dashboard report and can verify a date-shift replay.
- Added the root quick start, demo sequence, one-page design with limitations, and AI usage log. Generated and verified the Python lockfile alongside the existing frontend lockfile.
- Extracted a source-only archive into a fresh temporary workspace. Installed both lockfiles, passed Ruff lint and formatting, and passed all 75 backend tests against disposable PostgreSQL.
- Verified the one-command pipeline and date-shift replay from that checkout. The production Next.js build, live released count, and uniform suppression passed over loopback. The supplied dataset result remains 66 before and after shifting, with all 35 quality metrics matched.
- Packaged source and submission material at artifacts/clinicaflow-submission.zip. The archive excludes datasets, credentials, local databases, generated reports, and installed dependencies.

## Dashboard verification follow-up

- Applied the design in `verify.md` and added a side-by-side comparison of clean and malformed synthetic fixtures. The unknown patient rejection, incompatible lab value, and impossible date each increased from 0 to 1. The fixture cohort stayed at 10.
- Restored the loopback FastAPI process. The dashboard proxy returned 382 for the diabetes diagnosis and HTTP 403 for a zero-match query.
- Verified all 75 backend tests, the frontend production build and type check, and desktop and mobile dashboard behavior in Chrome. Replayed the shifted dataset against the original snapshot. The cohort stayed at 66 and all 35 quality metrics matched.

## Vercel synthetic demo preparation

- Approved separate synthetic hosted database and dashboard while retaining the local supplied-dataset workflow.
- Added generated synthetic report and protected-row export, a hosted PostgreSQL seeder with a restricted API role, Vercel FastAPI entrypoint, and frontend selection of bundled demo reports on Vercel.
- Completed `app.py` to export `clinicaflow.api:app`, added the API runtime dependencies to `[project.dependencies]` in `pyproject.toml` (and updated `uv.lock`) so Vercel installs them natively, preserved strict TLS modes with Neon pooler compatibility (`prepare_threshold=None`, `autocommit=True`) in `QueryStore._connect`, accepted `verify-ca`/`verify-full` and rejected blank passwords in `tests/seed_hosted_demo.py`, added `outputFileTracingIncludes` in `frontend/next.config.ts` to trace only the three aggregate demo JSON files (excluding `protected.json`), and removed the duplicate Decision 010 row from `decision-log.md`.
- Added `tests/test_hosted_demo.py` (5 passing tests). Verified `ruff check .`, `ruff format --check .`, `uv lock --check --offline`, `pytest` (40 passed, 40 skipped without `CLINICAFLOW_TEST_DSN`), `frontend` TypeScript check, and `npm run build` (Next.js production build).
- Seeded the hosted Neon PostgreSQL database with the synthetic 12-patient snapshot (`66b66d35-822c-4053-a240-6629b364effb`) and verified the least-privilege `clinicaflow_api` role over Neon's pooled TLS endpoint via `app:app` (`diagnosis=12`, `drug=12`, `lab_gt=10`, suppressed `lab_eq=HTTP 403`, invalid query `HTTP 422` without echoing input, `Cache-Control: no-store`, and `permission denied for table patients`).
- Live Vercel deployment still requires pushing the uncommitted changes to GitHub, deploying the separate Python API project at the repository root, and setting `CLINICAFLOW_QUERY_ORIGIN` on the `frontend` project (`https://clinicallens-gold.vercel.app/`). The currently deployed frontend is still running commit `f44e635`, so it displays "Dashboard report unavailable" and returns `HTTP 503` from `/api/query` until those steps are completed.

## Follow-up outside the local submission

- Profile peak memory before changing batch defaults. Full-fixture ingestion and both replay pipelines were verified in Phase 8.
- Competition upload and hosted deployment remain pending.
- The verified release uses local PostgreSQL, FastAPI, and Next.js.
