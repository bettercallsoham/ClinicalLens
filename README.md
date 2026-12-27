# ClinicaFlow

ClinicaFlow is a privacy-first clinical data platform for Dumroo Hackathon Problem 3.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run from the project root:

```sh
uv sync
uv run clinicaflow --data-dir "path/to/dataset"
```

The folder must contain `patients.csv`, `conditions.csv`, `medications.csv`, and `observations.csv`. The default command checks the filenames and exits with status 2 for configuration or file errors. The CLI accepts `--data-dir` and `--log-level`, which override `CLINICAFLOW_DATA_DIR` and `CLINICAFLOW_LOG_LEVEL`.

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

The command prints per-file and per-rule counts. The `clinicaflow.normalization_files`, `clinicaflow.normalization_rule_counts`, and `clinicaflow.normalization_audit` tables provide reconciliation, aggregate impacts, and local row lineage. The same source run and rule version reuse the committed result. See [ADR 002](docs/adr/002-versioned-normalization.md) for the rules and their limits.

## Publish a protected snapshot

Before ingesting, set `CLINICAFLOW_IDENTITY_KEY` to a randomly generated 32-byte key encoded as 64 hex characters. Set `CLINICAFLOW_IDENTITY_SCOPE` to a stable label for the dataset. Keep the key in a secret manager or the ignored local `.env`. Use the same key and scope for repeat loads of the same dataset.

Run ingestion and normalization, then use the normalization run ID.

```sh
uv run --group ingestion --env-file .env clinicaflow --anonymize NORMALIZATION_RUN_ID
```

The command prints a snapshot ID and reuses the published snapshot when repeated. Runs ingested without an identity key and scope require re-ingestion before publication. Keep the database local and restrict snapshot access to authorized application operators. See [ADR 003](docs/adr/003-protected-clinical-snapshots.md).

## Run the research cohort

Use the snapshot ID from `--anonymize`.

```sh
uv run --group ingestion --env-file .env clinicaflow --cohort SNAPSHOT_ID
```

The command prints distinct-patient counts for each cohort stage. Counts below 10 are suppressed. See [ADR 004](docs/adr/004-metformin-hba1c-cohort.md) for the exact rules and handling of leap-day birthdays.

## Checks

```sh
uv run --group ingestion pytest
uv run ruff check .
uv run ruff format --check .
```

Set `CLINICAFLOW_TEST_DSN` to a disposable local PostgreSQL database to run the transaction test. It writes synthetic ingestion runs and a failure record. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for phase status.
