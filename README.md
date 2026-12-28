# ClinicalLens

Privacy-first clinical data platform for **Dumroo Hackathon 2026 — Problem 3**. Converts raw patient CSVs into a normalized, pseudonymized PostgreSQL snapshot served through a suppressed aggregate Query API (`k ≥ 10`) and research dashboard.

- **Live dashboard:** https://clinicallens-gold.vercel.app/
- **Live Query API:** https://clinical-lens-delta.vercel.app/ - it says {"detail":"Not Found"} simply because the FastAPI backend has no homepage route defined at /. the backend is working:) 

## Research Result

> *How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?*

| Stage | Distinct patients |
| --- | ---: |
| Patients in snapshot | 3,539 |
| Type 2 diabetes (SNOMED `44054006`) | 382 |
| Dated metformin start (RxNorm `860975`) | 215 |
| Aged 18+ at first metformin date | 215 |
| Later HbA1c measurement (LOINC `4548-4`) | 206 |
| **Later HbA1c strictly above 5.7%** | **66** |

Verified invariant under ±400 Gregorian-year date shifting (**66** before / **66** after, **35/35** quality metrics matched) and both leap-day birthday conventions.

## Architecture

![ClinicalLens Architecture](architecture.png)

## Quick start

Requires Python 3.13, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node 20.9+, and local PostgreSQL. Copy `.env.example` to `.env` and set `CLINICAFLOW_DATA_DIR`, `CLINICAFLOW_DSN`, `CLINICAFLOW_IDENTITY_KEY` (64 hex chars), `CLINICAFLOW_IDENTITY_SCOPE`, and `CLINICAFLOW_API_DSN`.

```powershell
# 1. Run the full pipeline (ingest → normalize → anonymize → cohort → dashboard report)
uv run --locked --group ingestion --env-file .env python -m clinicaflow.pipeline --verify-shift --junit artifacts/adversarial.xml

# 2. Start the aggregate Query API (http://127.0.0.1:8000)
uv run --locked --group api --env-file .env python -m clinicaflow.api

# 3. Start the Next.js dashboard (http://127.0.0.1:3000)
cd frontend
npm.cmd ci
npm.cmd run dev
```

Individual pipeline stages are also available via `clinicaflow --ingest --data-dir PATH`, `--normalize RUN_ID`, `--anonymize NORM_RUN_ID`, and `--cohort SNAPSHOT_ID`.

## Query API

Connects via a separate read-only role (`clinicaflow_api`) with column-level `SELECT` grants only:

```sql
GRANT USAGE ON SCHEMA clinicaflow_research TO clinicaflow_api;
GRANT SELECT (snapshot_id) ON clinicaflow_research.snapshots TO clinicaflow_api;
GRANT SELECT (snapshot_id, patient_id, diagnosis_code) ON clinicaflow_research.conditions TO clinicaflow_api;
GRANT SELECT (snapshot_id, patient_id, drug_code, has_metformin) ON clinicaflow_research.medications TO clinicaflow_api;
GRANT SELECT (snapshot_id, patient_id, lab_code, unit, numeric_value) ON clinicaflow_research.observations TO clinicaflow_api;
```

| Endpoint | Counts distinct patients with |
| --- | --- |
| `GET /counts/diagnosis?code=44054006` | SNOMED diagnosis code (`382`) |
| `GET /counts/drug?drug=metformin` | Metformin ingredient or RxNorm code `860975` (`215`) |
| `GET /counts/lab?code=4548-4&unit=%25&op=gt&value=5.7` | Numeric lab in approved unit (`gt`, `gte`, `lt`, `lte`, `eq`) |

- Counts **0–9** return a uniform `HTTP 403` (`{"detail":"Count suppressed."}`).
- Invalid parameters return a sanitized `HTTP 422` without echoing input.
- Every query runs in a `REPEATABLE READ READ ONLY` transaction with `Cache-Control: no-store`.
- **Differencing limit:** Repeated overlapping threshold queries (e.g., counts of `16` and `15`) can still infer an individual. Production hardening would add fixed query templates, authenticated query budgets, and overlap review policies.

## Verification

```powershell
# Adversarial suite (requires CLINICAFLOW_TEST_DSN pointing to a disposable local DB)
uv run --group ingestion --group api pytest -m adversarial -vv

# Date-shift invariance (±400 Gregorian years / 146,097 days)
uv run --group ingestion --env-file .env python -m clinicaflow.date_shift --data-dir references/coherent-clinical-data-csv --output-dir shifted-data --seed demo --verify

# Quality comparison between two normalization runs
uv run --group postgres --env-file .env python -m clinicaflow.quality_diff BASELINE_ID CANDIDATE_ID --changes-only
```

| Adversarial input | System response | Sanitized audit |
| --- | --- | --- |
| HbA1c `6.8` in `mmol/mol` | Numeric reading cleared | `observations.csv`, record 2, `unresolved_unit` |
| HbA1c dated `2021-02-30` | Date cleared from temporal checks | `observations.csv`, record 2, `invalid_date` |
| Condition for missing patient | Orphan rejected | `conditions.csv`, record 3, `unknown_patient` |
| Single-patient lab query | Uniform `HTTP 403` refusal | `aggregate_refused kind=lab reason=minimum_count` |

## Hosted deployment (Vercel + Neon)

Two Vercel projects backed by Neon PostgreSQL (`clinicaflow_research`, snapshot `0156dc50-86d5-4508-b499-66c61f42bb12`, **291 MB**). Raw CSVs are excluded from Git (`observations.csv` is 233 MB). Decision 011 in [decision-log.md](decision-log.md) documents the override from the earlier synthetic demo.

| Project | Root Directory | Required Env Vars |
| --- | --- | --- |
| **Query API** (FastAPI `app:app`) | `.` | `CLINICAFLOW_HOSTED_DEMO=1`, `CLINICAFLOW_SNAPSHOT_ID=0156dc50-86d5-4508-b499-66c61f42bb12`, `CLINICAFLOW_API_DSN` (read-only `clinicaflow_api`, `sslmode=require`) |
| **Dashboard** (Next.js) | `frontend` | `CLINICAFLOW_QUERY_ORIGIN=https://<api-project>.vercel.app` |

`frontend/next.config.ts` traces only the aggregate `frontend/demo/dashboard.json` into the server bundle.

## Checks & Documentation

```powershell
uv run --group ingestion --group api pytest
uv run ruff check .
uv run ruff format --check .
```

See [PROJECT_STATUS.md](PROJECT_STATUS.md), [decision-log.md](decision-log.md), and [AI_USAGE.md](AI_USAGE.md).
