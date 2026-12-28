# ClinicalLens

ClinicalLens is a privacy-first clinical data platform for Dumroo Hackathon Problem 3.

## Vercel synthetic demo

The local workflow below continues to use the supplied CSVs and local PostgreSQL. The hosted demo uses a separate, synthetic 12-patient fixture. Its cohort count is 10. The supplied CSVs and local database remain on the developer machine.

1. Run the local pipeline setup described below. Generate the synthetic artifacts with `uv run --locked --group ingestion --env-file .env python tests/export_hosted_demo.py`. Commit the three aggregate JSON files in `frontend/demo/` and the synthetic `protected.json`. All four are generated from test fixtures.
2. Create a Neon PostgreSQL database from the Vercel Marketplace. Set `CLINICAFLOW_DEMO_ADMIN_DSN` locally to its unpooled owner DSN (`DATABASE_URL_UNPOOLED`) with `sslmode=require`. Generate a distinct password for the read-only role and set `CLINICAFLOW_DEMO_API_PASSWORD` locally. Run `uv run --locked --group ingestion python tests/seed_hosted_demo.py`. The seeder accepts only the generated synthetic snapshot and creates restricted research tables.
3. Import the repository into Vercel as a Python API project with the repository root as its Root Directory. Set `CLINICAFLOW_HOSTED_DEMO=1`, `CLINICAFLOW_SNAPSHOT_ID` to the ID in `frontend/demo/protected.json`, and `CLINICAFLOW_API_DSN` to a Neon connection string for `clinicaflow_api` with `sslmode=require`. The project entrypoint is `app:app` and its runtime dependencies are declared in `pyproject.toml` (`uv.lock`). Verify `/counts/diagnosis?code=44054006` returns `{"count":12}`.
4. Import the same repository as a separate Next.js project with Root Directory `frontend`. Set `CLINICAFLOW_QUERY_ORIGIN` to the HTTPS URL of the API project. `frontend/next.config.ts` traces only the three aggregate demo JSON files (excluding `protected.json`) into the server bundle. Deploy and check the dashboard cohort count of 10, the synthetic fixture comparison, the live diagnosis query, and the small-count refusal.

Keep the database owner DSN and role password in local secret storage or Vercel environment variables. Only the API project needs the read-only DSN. The local API continues to use the existing `.env` and `artifacts/snapshot.id`. The local dashboard continues to read `artifacts/dashboard.json`.

## Quick start

Use Python 3.13, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node 20.9 or newer, and local PostgreSQL. Copy `.env.example` to `.env` once. Set the dataset folder, a database-owner connection string, a random 32-byte identity key encoded as 64 hex characters, and a stable dataset scope. The supplied CSVs stay local and must be provided separately from the submission archive.

From the repository root, run the complete pipeline with the dataset path configured in `.env`:

```powershell
uv run --locked --group ingestion --env-file .env python -m clinicaflow.pipeline
```

Add `--data-dir PATH` to override the dataset location. Add `--verify-shift` to replay both versions and `--junit artifacts/adversarial.xml` to include actual adversarial results. The pipeline writes `artifacts/dashboard.json` and selects its snapshot via `artifacts/snapshot.id`.

Provision the separate read-only API role using the grants below and set `CLINICAFLOW_API_DSN` in `.env`. Start the API from the repository root:

```powershell
uv run --locked --group api --env-file .env python -m clinicaflow.api
```

In another terminal, start the dashboard and open `http://127.0.0.1:3000`:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

### Short demo

Prepare the report ahead of time with `--verify-shift` and the adversarial JUnit result. Show the reconciled source files and the **66** qualifying patients, then compare the date-shift result. Run a diagnosis, drug, or lab query and use the adversarial checks to show uniform suppression and sanitized validation.

See [DESIGN.md](DESIGN.md) for the one-page design and limits, and [AI_USAGE.md](AI_USAGE.md) for AI-assisted work and checks.

## Ingest into local PostgreSQL

Create a dedicated database on a local PostgreSQL server and use a role that can create the `clinicaflow` schema in it. Copy `.env.example` to `.env`, then set `CLINICAFLOW_DSN` to a DSN for that database. Use local credential storage or keep the credentials in the ignored `.env` file.

```sh
uv sync --group ingestion
uv run --group ingestion --env-file .env clinicaflow --ingest --data-dir "path/to/dataset"
```

The command prints counts per file and a run ID. Use `clinicaflow.ingestion_runs`, `clinicaflow.ingestion_files`, and `clinicaflow.ingestion_rejections` for local review. Lineage uses a CSV **record number** with the header at record 1. Quoted newlines stay within the same record. Each committed file balances rows seen against rows loaded and rejected. A header error or unreadable CSV framing rolls back all rows in that run and retains a sanitized failure entry. A subsequent ingest creates a new run.

Phase 2 stores a projection for downstream processing. Source patient identifiers, names, addresses, and other direct patient attributes stay out of PostgreSQL. The database retains clinical text and dates for later phases, so keep it local and restrict access to the ingestion operator. Stable research pseudonyms and normalization are scheduled for later phases.

## Normalize an ingestion run

Use the run ID printed by the ingestion command.

```sh
uv run --group ingestion --env-file .env clinicaflow --normalize RUN_ID
```

The command prints per-file and per-rule counts. The `clinicaflow.normalization_files`, `clinicaflow.normalization_rule_counts`, and `clinicaflow.normalization_audit` tables provide reconciliation, aggregate impacts, and local row lineage. The same source run and rule version reuse the committed result. See [Phase 3 notes](PROJECT_STATUS.md#phase-3-normalization-and-quality) for the rules and their limits.

## Publish a protected snapshot

Before ingesting, set `CLINICAFLOW_IDENTITY_KEY` to a randomly generated 32-byte key encoded as 64 hex characters. Set `CLINICAFLOW_IDENTITY_SCOPE` to a stable label for the dataset. Keep the key in a secret manager or the ignored local `.env`. Use the same key and scope for repeat loads of the same dataset.

Run ingestion and normalization, then use the normalization run ID.

```sh
uv run --group ingestion --env-file .env clinicaflow --anonymize NORMALIZATION_RUN_ID
```

The command prints a snapshot ID and reuses the published snapshot when repeated. Runs ingested without an identity key and scope require re-ingestion before publication. Keep the database local and restrict snapshot access to authorized application operators. See [Phase 4 notes](PROJECT_STATUS.md#phase-4-privacy-and-protected-snapshots).

## Run the research cohort

Use the snapshot ID from `--anonymize`.

```sh
uv run --group ingestion --env-file .env clinicaflow --cohort SNAPSHOT_ID
```

The command prints distinct-patient counts for each cohort stage. Counts below 10 are suppressed. See [Phase 5 notes](PROJECT_STATUS.md#phase-5-research-cohort) for the exact rules and handling of leap-day birthdays.

## Phase 6 aggregate Query API

The API reads the pipeline snapshot by default. Set `CLINICAFLOW_SNAPSHOT_ID` to override it. Set `CLINICAFLOW_API_DSN` to a separate local PostgreSQL read-only role. Install the API dependencies and start the loopback server with request access logging disabled.

```sh
uv sync --group api
uv run --group api --env-file .env python -m clinicaflow.api
```

Grant the pre-existing API role schema usage and only the columns required for counts.

```sql
GRANT USAGE ON SCHEMA clinicaflow_research TO clinicaflow_api;
GRANT SELECT (snapshot_id) ON clinicaflow_research.snapshots TO clinicaflow_api;
GRANT SELECT (snapshot_id, patient_id, diagnosis_code)
    ON clinicaflow_research.conditions TO clinicaflow_api;
GRANT SELECT (snapshot_id, patient_id, drug_code, has_metformin)
    ON clinicaflow_research.medications TO clinicaflow_api;
GRANT SELECT (snapshot_id, patient_id, lab_code, unit, numeric_value)
    ON clinicaflow_research.observations TO clinicaflow_api;
```

| Request | Counts distinct patients with |
| --- | --- |
| `GET /counts/diagnosis?code=44054006` | The specified SNOMED diagnosis code |
| `GET /counts/drug?drug=860975` | The specified RxNorm code. Use `drug=metformin` for the ingredient across formulations. |
| `GET /counts/lab?code=4548-4&unit=%25&op=gt&value=5.7` | At least one matching numeric lab in the specified unit. Operators are `gt`, `gte`, `lt`, `lte`, and `eq`. |

A released response contains only `count`. Every count from zero through nine uses the same HTTP 403 response. Invalid parameters receive HTTP 422 without echoing request values. Requests query one configured snapshot in read-only transactions and responses instruct clients and intermediaries to avoid caching.

### Differencing limits

The minimum count limits direct disclosure. Two permitted lab thresholds can still yield counts of 16 and 15 and reveal that one patient falls between those thresholds. Repeating related queries across thresholds or snapshots can compound that inference. A broader deployment could use fixed query templates and thresholds, authenticated query budgets, and a reviewed policy for overlapping releases. The current implementation is a local synthetic-data API with a fixed snapshot.

## Phase 7 adversarial checks

Set `CLINICAFLOW_TEST_DSN` to a disposable local PostgreSQL database. The live HTTP tests use a temporary least-privilege role, which requires `CREATEROLE` in the test database.

```sh
uv run --group ingestion --group api pytest -m adversarial -vv
```

| Deliberate input | Validation and response | Sanitized audit |
| --- | --- | --- |
| HbA1c `6.8` with `mmol/mol` | LOINC `4548-4` requires `%`. The normalized numeric reading is cleared and cannot satisfy the cohort. | `observations.csv`, record 2, `unit`, `unresolved_unit` |
| HbA1c dated `2021-02-30` | Calendar parsing clears the observation date. The reading cannot qualify as a later test. | `observations.csv`, record 2, `observation_date`, `invalid_date` |
| Condition referring to a missing patient | Ingestion rejects orphans. The normalization safeguard independently excludes a staged orphan in its regression fixture. | `conditions.csv`, record 3, `unknown_patient` |
| A lab-equality query matching one synthetic patient | The live API returns HTTP 403 with the same refusal as every below-threshold count. | `aggregate_refused kind=lab reason=minimum_count` |

The API runner emits the refusal event on stderr. Its audit contains the query category and a fixed reason. The tests also check that identifiers, filters, and the withheld count stay out of the response and the event.

## Phase 8 bonus verification

### Calendar date shifting

Use the date-shift utility to create a separate local copy of the four CSVs. Set the same database and identity settings used for publication when running with `--verify`.

```sh
uv run --group ingestion --env-file .env python -m clinicaflow.date_shift --data-dir references/coherent-clinical-data-csv --output-dir shifted-data --seed demo --verify
```

Each patient receives a reproducible signed offset of 400 Gregorian years, or 146,097 days. The leap-year pattern repeats over this cycle, so month and day, intervals, and the 18th-birthday comparison under either leap-day convention are preserved. Arbitrary short day offsets can change the birthday decision. The direction can look unrealistic in the calendar, so this copy is for invariance testing. Missing or malformed dates and rows without a known patient keep their source contents. The shifted CSVs still contain original identifiers and belong in private local storage.

`--verify` runs ingestion, normalization, publication, and the cohort on both folders and checks every aggregate under both leap-day conventions. A mismatch exits with failure. Omitting `--verify` generates the shifted files without a database.

### Aggregate quality comparison

Use two normalization run IDs to compare per-file reconciliation and affected-row counts. This helps identify when a change in inputs or rules shifts the research result.

```sh
uv run --group postgres --env-file .env python -m clinicaflow.quality_diff BASELINE_NORMALIZATION_ID CANDIDATE_NORMALIZATION_ID --changes-only
```

The local report includes both rule versions, counts and signed changes by stage, file, and rule. A rule absent from one run contributes zero affected rows for that run. Counts come from the existing audit records and the report contains aggregate metrics only.

## Phase 9 research dashboard

Publish a protected snapshot with `--anonymize`. Use that snapshot ID in both the dashboard export and `CLINICAFLOW_SNAPSHOT_ID` for the Query API. Optionally publish the corresponding shifted dataset and supply its snapshot ID to show verified before-and-after results.

From the repository root, run the adversarial tests against a disposable local database, then generate the local aggregate report.

```sh
uv run --group ingestion --group api --env-file .env pytest -m adversarial --junitxml artifacts/adversarial.xml
uv run --group postgres --env-file .env python -m clinicaflow.dashboard_report SNAPSHOT_ID --shifted-snapshot SHIFTED_SNAPSHOT_ID --junit artifacts/adversarial.xml
```

Start the existing Query API in a separate terminal. Use its documented read-only database role.

```sh
uv run --group api --env-file .env python -m clinicaflow.api
```

Start the Next.js workspace in another terminal, then open `http://127.0.0.1:3000`.

```sh
cd frontend
npm ci
npm run dev
```

The frontend reads `artifacts/dashboard.json` and proxies aggregate requests to `http://127.0.0.1:8000`. Set `CLINICAFLOW_REPORT_PATH` and `CLINICAFLOW_QUERY_ORIGIN` in `frontend/.env.local` to choose a different local report or loopback port. The report excludes patient records and test failure details. Pipeline progress reflects committed file reconciliation. Re-export and select **Refresh report** after a new run. The verification panels reflect the supplied test report and shifted snapshot comparison.

Use `npm run build` from `frontend` to verify the production bundle. The dashboard is local by default.

## Checks

```sh
uv run --group ingestion --group api pytest
uv run ruff check .
uv run ruff format --check .
```

Set `CLINICAFLOW_TEST_DSN` to a disposable local PostgreSQL database to run the transaction test. It writes synthetic ingestion runs and a failure record. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for phase status.
