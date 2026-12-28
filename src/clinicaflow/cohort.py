from dataclasses import dataclass
from importlib.resources import files
from uuid import UUID

import psycopg

from clinicaflow.config import ConfigurationError
from clinicaflow.storage import StorageError, connect_local

MIN_REPORT_COUNT = 10
RESEARCH_QUESTION = (
    "How many patients aged 18 or over when they started metformin, with type 2 "
    "diabetes, had at least one HbA1c above 5.7% after their first metformin date?"
)


@dataclass(frozen=True, slots=True)
class CohortCounts:
    total_patients: int
    type2_diabetes: int
    dated_metformin: int
    adult_feb28: int
    adult_mar1: int
    later_hba1c_feb28: int
    later_hba1c_mar1: int
    qualifying_feb28: int
    qualifying_mar1: int

    def report(self) -> tuple[tuple[str, str], ...]:
        return (
            ("Patients in snapshot", _publish_count(self.total_patients)),
            ("Patients with type 2 diabetes", _publish_count(self.type2_diabetes)),
            ("With a dated metformin start", _publish_count(self.dated_metformin)),
            (
                "Aged 18 or over at first metformin",
                _publish_count(self.adult_mar1, self.adult_feb28),
            ),
            (
                "With an HbA1c on a later day",
                _publish_count(self.later_hba1c_mar1, self.later_hba1c_feb28),
            ),
            (
                "With later HbA1c strictly above 5.7%",
                _publish_count(self.qualifying_mar1, self.qualifying_feb28),
            ),
        )


def _publish_count(strict: int, alternate: int | None = None) -> str:
    if strict < MIN_REPORT_COUNT:
        return "suppressed"
    if alternate is not None and strict != alternate:
        return "requires a leap-day birthday convention"
    return str(strict)


def run_cohort(dsn: str, snapshot_id: UUID) -> CohortCounts:
    """Return internal aggregate counts from a protected snapshot."""
    try:
        with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            exists = cursor.execute(
                "SELECT 1 FROM clinicaflow_research.snapshots WHERE snapshot_id = %s",
                (snapshot_id,),
            ).fetchone()
            if exists is None:
                raise ConfigurationError("The protected snapshot does not exist.")
            query = files("clinicaflow").joinpath("cohort.sql").read_text("utf-8")
            result = cursor.execute(query, {"snapshot": snapshot_id}).fetchone()
    except psycopg.Error:
        raise StorageError(
            "Could not run the cohort query on the local PostgreSQL snapshot."
        ) from None

    return CohortCounts(*result)
