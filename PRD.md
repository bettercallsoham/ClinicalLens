# Build **ClinicalLens**— Dumroo Hackathon 2026

You are my senior software engineer and technical collaborator. We are building a submission for **Dumroo Hackathon 2026 — Problem Statement 3: Mini Clinical Data Platform**.

Our objective is to build a technically excellent, reliable and well-documented solution that can compete for a top-10 finish.

We will build this project **phase by phase**. Do not attempt to implement everything in one shot.

## 1. Source of truth and project resources

I've already added the following resources to this repository:

- **Problem statement PDF:** Located in the `references/` folder. This is the authoritative source of truth for the hackathon requirements. Read it completely before making any technical decisions.
- **Dataset:** I've added the provided CSV dataset to the repository. Locate the actual data files and inspect their structure. Do not assume their location or filenames.

The problem statement takes precedence over assumptions, generic tutorials or your preferred implementation approach.

The expected dataset consists of four CSV files:

- `patients.csv`
- `conditions.csv`
- `medications.csv`
- `observations.csv`

Never modify the original dataset files. Never upload the dataset to an external service or commit it to GitHub.

## 2. What we are building

**Project name: ClinicalLens**

A privacy-first clinical data platform that converts raw patient records into a clean, normalized, anonymized dataset that researchers can query safely.

This is not simply a CSV processing script or a dashboard.

We want a reusable data processing pipeline with:

- Reliable ingestion.
- Data normalization and validation.
- Deduplication and missing-value handling.
- Rejection tracking and data lineage.
- Stable patient anonymization.
- Privacy-preserving aggregate query API.
- Reproducible research results.
- Adversarial input testing.
- A polished, understandable demonstration.

Every implementation decision should be justified by correctness, privacy, maintainability and reproducibility.

## 3. Mandatory research question

The platform must answer this exact question from the problem statement:

"How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?"

Important rules:

1. Type 2 diabetes appears as `Diabetes`, with SNOMED code `44054006`.
2. A diagnosis can be counted from any date.
3. The first metformin date is the earliest `START` date of any metformin medication row.
4. The patient's age must be calculated on their first metformin date.
5. HbA1c uses LOINC code `4548-4` and is measured in percentage.
6. Count an HbA1c measurement only when it occurs on a calendar day strictly later than the first metformin date.
7. The HbA1c value must be strictly greater than 5.7%.
8. Use calendar dates as written in the files, not timezone conversions.
9. Count distinct qualifying patients, not individual observations or medication rows.

Do not hardcode patient IDs, expected answers or dataset-specific assumptions.

All cohort selection and calculations must be implemented programmatically and independently testable.

## 4. Development philosophy

Follow these rules throughout development:

- Read existing code before modifying it.
- Never rebuild an existing feature without understanding its current implementation.
- Don't overengineer.
- Prefer deterministic, testable logic over unnecessary LLM integration.
- Avoid loading the entire dataset into memory unnecessarily.
- Account for a development machine with limited RAM.
- Use streaming or chunked processing where appropriate.
- Never silently discard invalid records.
- Never expose personal information in logs, errors, API responses, screenshots or reports.
- Never fabricate metrics, test results or research answers.
- Do not use real patient data.
- Keep the code understandable enough that I can explain and modify it during a 15-minute technical evaluation.

Use AI coding tools responsibly. Verify generated code rather than trusting it blindly.

## 5. Development roadmap

Follow these phases in order.

### Phase 0 — Repository reconnaissance and technical plan

Before coding:

1. Inspect the existing repository structure.
2. Read the complete problem statement PDF in `references/`.
3. Locate and inspect all provided CSV files.
4. Examine their headers, data types, date formats, null values and duplicate patterns.
5. Identify the foreign-key relationships between the datasets.
6. Determine the appropriate processing strategy for approximately 1.48 million observation records.
7. Identify existing project configurations and dependencies.

Then produce:

- A summary of the actual requirements.
- An overview of the dataset schemas.
- Potential data quality problems.
- Proposed architecture.
- Technology recommendations with reasons.
- A detailed implementation plan for the remaining phases.

Do not assume a particular database or framework without considering the dataset size and machine resources.

**Stop after Phase 0 and present your findings. Do not start implementing subsequent phases until I review the plan.**

### Phase 1 — Project foundation

After approval:

- Establish a clean project structure.
- Configure dependencies and environment variables.
- Add configuration management.
- Establish logging without exposing identifying data.
- Create the CLI entry point.
- Implement `--data-dir` so the pipeline accepts an arbitrary dataset folder.
- Add a testing framework.
- Configure `.gitignore` to exclude datasets, secrets, generated artifacts and local databases.

### Phase 2 — Data ingestion and audit trail

Load the four CSV files into one persistent data store.

Requirements:

- Validate required columns and schemas.
- Handle large CSV files efficiently.
- Validate patient relationships.
- Identify invalid records.
- Record every rejected or removed row with its reason.
- Preserve useful source lineage, such as source filename and row number.
- Avoid storing raw identifying information in rejection reports.

Create ingestion statistics for every file.

### Phase 3 — Normalization and data quality

Implement:

- Consistent date representation.
- Generic drug-name normalization.
- Consistent measurement units per lab test.
- Duplicate detection and handling.
- Missing-value handling.
- Unknown-patient validation.
- Invalid-date detection.
- Data type validation.

For every normalization rule, report:

- What the rule does.
- Why we chose it.
- How many records it affected.
- How it affects downstream analysis.

Do not silently modify data.

### Phase 4 — Privacy and anonymization

Implement stable pseudonymous identifiers.

Replace:

- Patient names.
- Addresses.
- Patient IDs.
- All other identifying numbers.

Requirements:

- Stable synthetic IDs across repeated executions with the same configured identity key.
- No identifying details in API outputs, logs or generated reports.
- No direct patient-level data exposure through research endpoints.
- Keep any identity-mapping mechanism separate from researcher-facing data.
- Protect secrets and never commit keys.

Document the privacy model, limitations and threat assumptions.

### Phase 5 — Research query engine

Implement the exact metformin/HbA1c research question.

Keep each cohort condition independently testable.

Provide intermediate aggregate statistics so we can understand how the final cohort was selected, without exposing individual patient records.

Test edge cases, particularly:

- Patient turns 18 on the metformin date.
- Patient is younger than 18 on that date.
- Multiple metformin rows.
- Multiple diagnoses.
- HbA1c on the same calendar day.
- HbA1c on a later calendar day.
- HbA1c exactly equal to 5.7%.
- Multiple qualifying HbA1c measurements.
- Missing birth dates and missing medication dates.

The result must be calculated from the dataset, never hardcoded.

### Phase 6 — Privacy-preserving Query API

Create an API that supports aggregate queries by:

- Diagnosis.
- Drug.
- Lab value.

Mandatory privacy rule:

**Refuse to return counts below 10.**

Also:

- Never return individual patient records.
- Validate query parameters.
- Return understandable error messages.
- Avoid leaking patient identifiers through response metadata.
- Document how multiple related queries could potentially reveal an individual through differencing or repeated inference.

The problem asks us to explain the latter protection in writing; implement additional safeguards only where justified and clearly document the scope.

### Phase 7 — Adversarial testing

Create at least three deliberately bad inputs.

Include examples such as:

1. An HbA1c observation supplied in an incorrect unit.
2. An impossible or invalid date.
3. A record referring to an unknown patient.

Also test privacy-related edge cases, including a query designed to isolate a single patient.

For each test, demonstrate:

- The attack or malformed input.
- The validation mechanism.
- The system response.
- Whether the record was rejected or safely handled.
- The resulting audit entry.

Make these tests reproducible through automated tests or executable commands.

### Phase 8 — Bonus engineering

Once all mandatory requirements pass, implement:

**Date-shifting invariance**

Shift all dates for each patient by the same amount across all four datasets.

Re-run the complete pipeline and prove that the research answer remains unchanged.

Include:

- A reproducible date-shifting utility.
- Tests for temporal relationships.
- Before-and-after aggregate verification.
- A clear explanation of why the answer should remain invariant.

Also add one original feature that genuinely improves the platform, rather than adding unnecessary UI functionality.

A useful candidate is a data quality and transformation lineage report.

### Phase 9 — Frontend and demo experience

Only after the backend and tests work:

Build a polished frontend that demonstrates:

- Dataset ingestion status.
- Processing progress.
- Data quality statistics.
- Normalization and rejection summaries.
- Privacy status.
- Research question and resulting aggregate answer.
- Query API functionality.
- Adversarial test results.
- Date-shift verification.

Use meaningful visualizations and a professional interface.

Do not display patient names, addresses, IDs or individual clinical records.

The frontend must show actual backend results rather than mock data.

### Phase 10 — Final verification and submission

Prepare:

- Complete source code.
- Setup instructions.
- One-command pipeline execution.
- API documentation.
- Automated test suite.
- Short demonstration workflow.
- One-page design document.
- Known limitations and omitted features.
- AI usage log.

The AI log must explain:

- What AI tools were used for.
- Where AI-generated suggestions were incorrect.
- What we changed, rejected or independently verified.

Ensure the dataset is excluded from the submission.

Test the entire project from a clean environment.

## 6. Judging priorities

The hackathon evaluates:

| Criterion            | Points |
| -------------------- | -----: |
| Data correctness     |     25 |
| Privacy and safety   |     25 |
| Code quality         |     20 |
| Original thinking    |     15 |
| Demo and explanation |     15 |

Optimize for these criteria.

Do not prioritize frontend appearance over correctness, privacy or testability.

## 7. How we will collaborate

We are developing this incrementally.

For every phase:

1. Explain the intended implementation.
2. Identify relevant files before editing.
3. Implement only the approved phase.
4. Run relevant tests.
5. Inspect the results.
6. Fix errors before declaring completion.
7. Summarize files created or modified.
8. Explain important technical decisions.
9. List known issues and remaining work.
10. Recommend the next phase.

Do not silently proceed to the next phase.

Do not replace working implementations unnecessarily.

If you encounter a missing requirement or ambiguity in the source PDF, bring it to my attention instead of inventing a rule.

Keep a `PROJECT_STATUS.md` file updated with completed phases, current implementation status, test results and pending work.

## Starting instruction

**Start with Phase 0 only.**

Inspect the repository, read the source-of-truth PDF in `references/`, inspect the actual CSV dataset and give me your technical findings and proposed architecture.

Do not generate the entire application. Do not jump ahead.

We will review the architecture together and then implement Phase 1.
