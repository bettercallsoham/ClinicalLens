# ClinicaFlow project status

## Phase 0 completed

- Read `AGENT.md` and reviewed both pages of the hackathon brief.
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
| Testing | pytest |~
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
- uv and Ruff downloads timed out in this environment. The uv lockfile, sync verification, and Ruff checks are pending.

## Pending work

- Phase 2 will implement ingestion, schema validation, and the audit trail in PostgreSQL after review. The planned loading approach is bounded Polars processing and batched PostgreSQL writes, with benchmark results to determine batch defaults.
- The required cohort calculation belongs to Phase 5. Frontend, containers, and deployment are scheduled for later phases.

The plan uses **ClinicaFlow**, the project name specified in the body of `AGENT.md`. Its heading uses **ClinicalLens**.
~