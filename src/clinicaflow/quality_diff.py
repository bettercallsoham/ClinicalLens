"""Compare aggregate data-quality lineage across two normalization runs."""

import os
from dataclasses import dataclass
from uuid import UUID

from clinicaflow.cli import ArgumentParser
from clinicaflow.config import ConfigurationError

METRICS_SQL = """
WITH selected AS (
    SELECT normalization_id, ingestion_run_id
    FROM clinicaflow.normalization_runs WHERE normalization_id = ANY(%s)
)
SELECT selected.normalization_id, file.source_file, 'ingestion',
       metric.name, metric.total
FROM selected JOIN clinicaflow.ingestion_files AS file
  ON file.run_id = selected.ingestion_run_id
CROSS JOIN LATERAL (
    VALUES ('rows_seen', file.rows_seen), ('rows_loaded', file.rows_loaded),
           ('rows_rejected', file.rows_rejected)
) AS metric(name, total)
UNION ALL
SELECT selected.normalization_id, rejection.source_file, 'ingestion_rule',
       rejection.reason, count(*)
FROM selected JOIN clinicaflow.ingestion_rejections AS rejection
  ON rejection.run_id = selected.ingestion_run_id
GROUP BY selected.normalization_id, rejection.source_file, rejection.reason
UNION ALL
SELECT file.normalization_id, file.source_file, 'normalization',
       metric.name, metric.total
FROM selected JOIN clinicaflow.normalization_files AS file USING (normalization_id)
CROSS JOIN LATERAL (
    VALUES ('rows_seen', file.rows_seen), ('rows_kept', file.rows_kept),
           ('rows_excluded', file.rows_excluded)
) AS metric(name, total)
UNION ALL
SELECT rules.normalization_id, rules.source_file, 'normalization_rule',
       rules.rule, rules.rows_affected
FROM selected
JOIN clinicaflow.normalization_rule_counts AS rules USING (normalization_id)
"""


@dataclass(frozen=True, slots=True)
class Change:
    source_file: str
    stage: str
    metric: str
    before: int
    after: int

    @property
    def delta(self) -> int:
        return self.after - self.before


def compare_runs(
    dsn: str, baseline: UUID, candidate: UUID
) -> tuple[str, str, tuple[Change, ...]]:
    import psycopg

    from clinicaflow.storage import StorageError, connect_local

    run_ids = [baseline, candidate]
    try:
        with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            versions = dict(
                cursor.execute(
                    "SELECT normalization_id, rule_version "
                    "FROM clinicaflow.normalization_runs "
                    "WHERE normalization_id = ANY(%s)",
                    (run_ids,),
                ).fetchall()
            )
            if baseline not in versions or candidate not in versions:
                raise ConfigurationError(
                    "A requested normalization run does not exist."
                )
            metrics = {run_id: {} for run_id in run_ids}
            for run_id, source, stage, metric, total in cursor.execute(
                METRICS_SQL, (run_ids,)
            ):
                metrics[run_id][source, stage, metric] = total
    except psycopg.Error:
        raise StorageError("Could not compare local PostgreSQL quality runs.") from None

    before, after = metrics[baseline], metrics[candidate]
    changes = tuple(
        Change(*key, before.get(key, 0), after.get(key, 0))
        for key in sorted(before.keys() | after.keys())
    )
    return versions[baseline], versions[candidate], changes


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(
        prog="python -m clinicaflow.quality_diff", allow_abbrev=False
    )
    parser.add_argument("baseline", metavar="BASELINE_NORMALIZATION_ID", type=UUID)
    parser.add_argument("candidate", metavar="CANDIDATE_NORMALIZATION_ID", type=UUID)
    parser.add_argument("--changes-only", action="store_true")
    args = parser.parse_args(argv)
    dsn = os.environ.get("CLINICAFLOW_DSN", "")
    if not dsn.strip():
        print("Set CLINICAFLOW_DSN to connect to local PostgreSQL.")
        return 2
    try:
        baseline, candidate, changes = compare_runs(dsn, args.baseline, args.candidate)
    except ConfigurationError as error:
        print(str(error))
        return 2
    except ImportError:
        print("Install PostgreSQL dependencies with uv sync --group postgres.")
        return 2
    except Exception:
        print("Could not compare local PostgreSQL quality runs.")
        return 2

    print(f"Normalization rule versions: before {baseline}, after {candidate}")
    visible = [change for change in changes if not args.changes_only or change.delta]
    if not visible:
        print("No metrics to display.")
        return 0
    print("File | Stage | Metric | Before | After | Change")
    for change in visible:
        print(
            f"{change.source_file} | {change.stage} | {change.metric} | "
            f"{change.before} | {change.after} | {change.delta:+d}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
