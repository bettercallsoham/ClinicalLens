import os
import secrets
from collections import Counter
from datetime import date
from importlib.resources import files
from uuid import uuid4

import pytest


@pytest.fixture
def adversarial_db():
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to a disposable PostgreSQL database")
    pytest.importorskip("psycopg")
    return dsn


def seed_patient(dsn, observed_date=None, unit=None):
    from clinicaflow.identity import Identity
    from clinicaflow.storage import _store_identities, connect_local

    run = uuid4()
    identity = Identity.from_config(secrets.token_hex(32), "malformed-fixture")
    package = files("clinicaflow")
    with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
        for name in ("schema.sql", "identity.sql", "normalization.sql"):
            cursor.execute(package.joinpath(name).read_text("utf-8"))
        cursor.execute(
            "INSERT INTO clinicaflow.ingestion_runs (run_id, started_at, status) "
            "VALUES (%s, now(), 'completed')",
            (run,),
        )
        cursor.execute(
            "INSERT INTO clinicaflow.patients VALUES (%s, 2, 2, '1980-01-01', '')",
            (run,),
        )
        _store_identities(cursor, run, identity, {"synthetic-known-patient": 2})
        if observed_date is not None:
            cursor.execute(
                "INSERT INTO clinicaflow.conditions "
                "VALUES (%s, 2, 2, '2020-01-01', '', NULL, '44054006', '')",
                (run,),
            )
            cursor.execute(
                """
                INSERT INTO clinicaflow.medications
                VALUES (%s, 2, 2, '2020-01-02', '', NULL, NULL, '860975',
                        'Metformin 500 MG Oral Tablet', '', '', '', '', '', '')
                """,
                (run,),
            )
            cursor.execute(
                """
                INSERT INTO clinicaflow.observations
                VALUES (%s, 2, 2, %s, NULL, '4548-4', '', '6.8', %s, 'numeric')
                """,
                (run, observed_date, unit),
            )
    return run


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("raw_date", "raw_unit", "field", "reason", "typed_day", "numeric_present"),
    [
        ("2021-03-01", "mmol/mol", "unit", "unresolved_unit", date(2021, 3, 1), False),
        ("2021-02-30", "%", "observation_date", "invalid_date", None, True),
    ],
    ids=["wrong-hba1c-unit", "impossible-date"],
)
def test_malformed_lab_has_safe_effect_and_audit(
    adversarial_db, raw_date, raw_unit, field, reason, typed_day, numeric_present
):
    from clinicaflow.cohort import run_cohort
    from clinicaflow.normalization import normalize
    from clinicaflow.privacy import anonymize
    from clinicaflow.storage import connect_local

    run = seed_patient(adversarial_db, raw_date, raw_unit)
    normalized, _, _ = normalize(adversarial_db, run)
    snapshot = anonymize(adversarial_db, normalized)
    cohort = run_cohort(adversarial_db, snapshot)
    assert (cohort.adult_mar1, cohort.later_hba1c_mar1, cohort.qualifying_mar1) == (
        1,
        0,
        0,
    )
    with connect_local(adversarial_db) as conn:
        report = conn.execute(
            """
            SELECT source_file, source_record, field, rule
            FROM clinicaflow.normalization_audit
            WHERE normalization_id = %s AND rule = %s
            """,
            (normalized, reason),
        ).fetchall()
        assert report == [("observations.csv", 2, field, reason)]
        assert conn.execute(
            """
            SELECT observation_date, numeric_value IS NOT NULL
            FROM clinicaflow_research.observations WHERE snapshot_id = %s
            """,
            (snapshot,),
        ).fetchone() == (typed_day, numeric_present)
        assert conn.execute(
            """
            SELECT date_raw, units_raw
            FROM clinicaflow.observations WHERE run_id = %s
            """,
            (run,),
        ).fetchone() == (raw_date, raw_unit)


@pytest.mark.adversarial
def test_normalization_defense_rejects_orphan_and_audits(adversarial_db):
    from psycopg.errors import ForeignKeyViolation

    from clinicaflow.normalization import _write_batch
    from clinicaflow.sources import SOURCES
    from clinicaflow.storage import connect_local

    run = seed_patient(adversarial_db)
    normalized = uuid4()
    source = next(item for item in SOURCES if item.name == "conditions")
    tallies = Counter()
    with (
        connect_local(adversarial_db) as conn,
        conn.transaction(),
        conn.cursor() as cursor,
    ):
        cursor.execute(
            """
            INSERT INTO clinicaflow.normalization_runs
                (normalization_id, ingestion_run_id, rule_version)
            VALUES (%s, %s, 'orphan-guard-test')
            """,
            (normalized, run),
        )
        with pytest.raises(ForeignKeyViolation), conn.transaction():
            cursor.execute(
                """
                INSERT INTO clinicaflow.conditions
                VALUES (%s, 3, 999, '2021-03-01', '', NULL, '44054006', '')
                """,
                (run,),
            )
        # Exercise the normalizer's defense using the shape of an orphan read.
        orphan = (3, 999, "2021-03-01", "", None, "44054006", "", False, False)
        _write_batch(cursor, source, [orphan], normalized, {}, tallies)
        assert tallies == Counter(excluded=1)
        assert cursor.execute(
            "SELECT count(*) FROM clinicaflow.normalized_conditions "
            "WHERE normalization_id = %s",
            (normalized,),
        ).fetchone() == (0,)
        assert cursor.execute(
            """
            SELECT source_file, source_record, field, rule
            FROM clinicaflow.normalization_audit WHERE normalization_id = %s
            """,
            (normalized,),
        ).fetchall() == [("conditions.csv", 3, "row", "unknown_patient")]
