# ClinicaFlow

ClinicaFlow is a privacy-first clinical data platform for Dumroo Hackathon Problem 3. The Phase 1 CLI checks whether a local folder contains the four expected input files.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the project root:

```sh
uv sync
uv run clinicaflow --data-dir "path/to/dataset"
```

The folder can be anywhere on the local machine. It must contain `patients.csv`, `conditions.csv`, `medications.csv`, and `observations.csv`. The check reads file metadata only and exits with status 2 for configuration or file errors.

Set `CLINICAFLOW_DATA_DIR` or pass `--data-dir` to supply the folder. Set `CLINICAFLOW_LOG_LEVEL` or pass `--log-level` to control logging. CLI options take precedence. To use a file for environment variables, copy `.env.example` to `.env` and run `uv run --env-file .env clinicaflow`.

## Checks

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

`pyproject.toml` declares the optional `ingestion` and `api` dependency groups for later phases. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the selected stack and phase status.
