"""Export operator metrics for the local dashboard without exposing clinical rows."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID
from xml.etree import ElementTree

from clinicaflow.cli import ArgumentParser
from clinicaflow.config import ConfigurationError

CHECKS = {
    "test_malformed_lab_has_safe_effect_and_audit[wrong-hba1c-unit]": (
        "Wrong HbA1c unit",
        "Incompatible numeric value cleared",
    ),
    "test_malformed_lab_has_safe_effect_and_audit[impossible-date]": (
        "Impossible observation date",
        "Invalid date excluded from temporal analysis",
    ),
    "test_normalization_defense_rejects_orphan_and_audits": (
        "Unknown patient reference",
        "Orphan rejected and audited",
    ),
    "test_single_patient_lab_query_is_refused_and_audited": (
        "Single-patient query",
        "Returned HTTP 403 and a sanitized refusal event",
    ),
}
PRIORITY = {"not_run": 0, "passed": 1, "skipped": 2, "failed": 3}

RUN_SQL = """
SELECT normalization.normalization_id, normalization.ingestion_run_id,
       normalization.rule_version, snapshot.privacy_version
FROM clinicaflow_research.snapshots AS snapshot
JOIN clinicaflow_private.snapshot_sources AS source USING (snapshot_id)
JOIN clinicaflow.normalization_runs AS normalization USING (normalization_id)
WHERE snapshot.snapshot_id = %s
"""

FILES_SQL = """
SELECT input.source_file, input.rows_seen, input.rows_loaded, input.rows_rejected,
       clean.rows_kept, clean.rows_excluded
FROM clinicaflow.ingestion_files AS input
JOIN clinicaflow.normalization_files AS clean USING (source_file)
WHERE input.run_id = %s AND clean.normalization_id = %s
ORDER BY input.source_file
"""

RULES_SQL = """
SELECT 'ingestion', reason, count(*)
FROM clinicaflow.ingestion_rejections WHERE run_id = %s GROUP BY reason
UNION ALL
SELECT 'normalization', rule, sum(rows_affected)::bigint
FROM clinicaflow.normalization_rule_counts WHERE normalization_id = %s GROUP BY rule
ORDER BY 3 DESC, 1, 2
"""


def adversarial_results(junit: Path | None) -> list[dict]:
    outcomes = dict.fromkeys(CHECKS, "not_run")
    if junit is not None:
        try:
            suite = ElementTree.parse(junit)
        except (OSError, ElementTree.ParseError):
            raise ConfigurationError(
                "Could not read the adversarial test results."
            ) from None
        for case in suite.iter("testcase"):
            name = case.get("name")
            if name not in CHECKS:
                continue
            if case.find("failure") is not None or case.find("error") is not None:
                status = "failed"
            elif case.find("skipped") is not None:
                status = "skipped"
            else:
                status = "passed"
            if PRIORITY[status] > PRIORITY[outcomes[name]]:
                outcomes[name] = status
    return [
        {"label": labels[0], "effect": labels[1], "status": outcomes[name]}
        for name, labels in CHECKS.items()
    ]


def _metrics(dsn: str, snapshot: UUID) -> tuple[tuple, list[dict], list[dict]]:
    import psycopg

    from clinicaflow.storage import StorageError, connect_local

    try:
        with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            run = cur.execute(RUN_SQL, (snapshot,)).fetchone()
            if run is None:
                raise ConfigurationError("The protected snapshot is unavailable.")
            normal_id, ingest_id, _, _ = run
            files = [
                dict(
                    zip(
                        ("file", "seen", "loaded", "rejected", "kept", "excluded"),
                        row,
                        strict=True,
                    )
                )
                for row in cur.execute(FILES_SQL, (ingest_id, normal_id))
            ]
            rules = [
                {"stage": stage, "rule": rule, "count": count}
                for stage, rule, count in cur.execute(RULES_SQL, (ingest_id, normal_id))
            ]
            return run, files, rules
    except psycopg.Error:
        raise StorageError(
            "Could not read dashboard metrics from local PostgreSQL."
        ) from None


def _count(value: str) -> dict:
    if value.isdecimal():
        return {"count": int(value), "status": "released"}
    return {
        "count": None,
        "status": "suppressed" if value == "suppressed" else "ambiguous",
    }


def build_report(
    dsn: str, snapshot: UUID, *, shifted: UUID | None = None, junit: Path | None = None
) -> dict:
    from clinicaflow.cohort import MIN_REPORT_COUNT, RESEARCH_QUESTION, run_cohort
    from clinicaflow.quality_diff import compare_runs
    from clinicaflow.sources import SOURCES

    if shifted == snapshot:
        raise ConfigurationError(
            "Date-shift verification requires two distinct snapshots."
        )
    run, files, rules = _metrics(dsn, snapshot)
    normal_id, _, rule_version, privacy_version = run
    before_counts = run_cohort(dsn, snapshot)
    cohort = [
        {"label": label, **_count(value)} for label, value in before_counts.report()
    ]
    comparison = None
    if shifted is not None:
        other, _, _ = _metrics(dsn, shifted)
        after_counts = run_cohort(dsn, shifted)
        _, _, changes = compare_runs(dsn, normal_id, other[0])
        comparison = {
            "cohort_matches": before_counts == after_counts,
            "metrics": len(changes),
            "changed_metrics": sum(change.delta != 0 for change in changes),
            "before": cohort[-1]["count"],
            "after": _count(after_counts.report()[-1][1])["count"],
        }
    return {
        "version": 1,
        "exported_at": datetime.now(UTC).isoformat(),
        "expected_files": len(SOURCES),
        "files": files,
        "rules": rules,
        "cohort": cohort,
        "question": RESEARCH_QUESTION,
        "privacy": {
            "snapshot_version": privacy_version,
            "rules_version": rule_version,
            "minimum_count": MIN_REPORT_COUNT,
        },
        "adversarial": adversarial_results(junit),
        "date_shift": comparison,
    }


def write_report(report: dict, output: Path) -> None:
    if output.suffix.lower() != ".json":
        raise ConfigurationError("Choose a JSON file for the dashboard report.")
    output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with NamedTemporaryFile(
            "w", dir=output.parent, encoding="utf-8", delete=False
        ) as handle:
            temp_path = Path(handle.name)
            json.dump(report, handle, indent=2)
            handle.write("\n")
        temp_path.replace(output)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(
        prog="python -m clinicaflow.dashboard_report", allow_abbrev=False
    )
    parser.add_argument("snapshot", type=UUID)
    parser.add_argument("--shifted-snapshot", type=UUID)
    parser.add_argument("--junit", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/dashboard.json"))
    args = parser.parse_args(argv)
    dsn = os.environ.get("CLINICAFLOW_DSN", "")
    if not dsn.strip():
        print("Set CLINICAFLOW_DSN to connect to local PostgreSQL.")
        return 2
    try:
        report = build_report(
            dsn, args.snapshot, shifted=args.shifted_snapshot, junit=args.junit
        )
        write_report(report, args.output)
    except ConfigurationError as error:
        print(str(error))
        return 2
    except (ImportError, OSError, RuntimeError):
        print("Could not export dashboard metrics.")
        return 2
    print("Aggregate dashboard report exported.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
