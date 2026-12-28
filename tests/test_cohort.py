import os
from datetime import date
from decimal import Decimal
from importlib.resources import files
from uuid import uuid4

import pytest

from clinicaflow.cli import main

BIRTH = date(2000, 6, 15)
FIRST = date(2018, 6, 15)
LATER = date(2018, 6, 16)
DIABETES = ("44054006",)
METFORMIN = ((FIRST, True),)
QUALIFYING = ((LATER, "4548-4", "6.2", "%"),)
PRIVATE_PATIENT = "fixture-patient-private-marker"


@pytest.fixture(scope="module")
def cohort_db():
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to a disposable PostgreSQL database")
    pytest.importorskip("psycopg")
    from clinicaflow.storage import connect_local

    package = files("clinicaflow")
    with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
        for schema in (
            "schema.sql",
            "normalization.sql",
            "identity.sql",
            "privacy.sql",
        ):
            cursor.execute(package.joinpath(schema).read_text("utf-8"))
    return dsn


def seed_snapshot(dsn, birth, diagnoses, starts, labs):
    from clinicaflow.storage import connect_local

    snapshot = uuid4()
    with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
        cursor.execute(
            "INSERT INTO clinicaflow_research.snapshots VALUES (%s, 'test')",
            (snapshot,),
        )
        cursor.execute(
            "INSERT INTO clinicaflow_research.patients VALUES (%s, %s, %s)",
            (snapshot, PRIVATE_PATIENT, birth),
        )
        cursor.executemany(
            "INSERT INTO clinicaflow_research.conditions "
            "(snapshot_id, patient_id, diagnosis_code) VALUES (%s, %s, %s)",
            [(snapshot, PRIVATE_PATIENT, code) for code in diagnoses],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow_research.medications "
            "(snapshot_id, patient_id, start_date, has_metformin) "
            "VALUES (%s, %s, %s, %s)",
            [
                (snapshot, PRIVATE_PATIENT, start, is_metformin)
                for start, is_metformin in starts
            ],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow_research.observations "
            "(snapshot_id, patient_id, observation_date, "
            "lab_code, numeric_value, unit) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [
                (
                    snapshot,
                    PRIVATE_PATIENT,
                    day,
                    code,
                    Decimal(value) if value else None,
                    unit,
                )
                for day, code, value, unit in labs
            ],
        )
    return snapshot


@pytest.mark.parametrize(
    ("birth", "diagnoses", "starts", "labs", "expected"),
    [
        (BIRTH, DIABETES, METFORMIN, QUALIFYING, (1, 1, 1, 1, 1)),
        (BIRTH, ("wrong-code",), METFORMIN, QUALIFYING, (1, 0, 0, 0, 0)),
        (BIRTH, DIABETES, ((FIRST, False),), QUALIFYING, (1, 1, 0, 0, 0)),
        (BIRTH, DIABETES, ((None, True),), QUALIFYING, (1, 1, 0, 0, 0)),
        (None, DIABETES, METFORMIN, QUALIFYING, (1, 1, 1, 0, 0)),
        (date(2000, 6, 16), DIABETES, METFORMIN, QUALIFYING, (1, 1, 1, 0, 0)),
        (BIRTH, DIABETES, METFORMIN + ((None, True),), QUALIFYING, (1, 1, 1, 1, 1)),
        (BIRTH, DIABETES, METFORMIN + ((LATER, True),), QUALIFYING, (1, 1, 1, 1, 1)),
        (
            BIRTH,
            DIABETES,
            METFORMIN + ((date(2018, 6, 14), True),),
            QUALIFYING,
            (1, 1, 1, 0, 0),
        ),
        (
            BIRTH,
            DIABETES,
            METFORMIN + ((date(2018, 6, 14), False),),
            QUALIFYING,
            (1, 1, 1, 1, 1),
        ),
        (BIRTH, DIABETES, METFORMIN, ((FIRST, "4548-4", "6.2", "%"),), (1, 1, 1, 1, 0)),
        (
            BIRTH,
            DIABETES,
            METFORMIN,
            ((LATER, "4548-4", "5.700", "%"),),
            (1, 1, 1, 1, 0),
        ),
        (
            BIRTH,
            DIABETES,
            METFORMIN,
            ((LATER, "4548-4", "5.70001", "%"),),
            (1, 1, 1, 1, 1),
        ),
        (
            BIRTH,
            DIABETES,
            METFORMIN,
            ((LATER, "4548-4", "6.2", "mg/L"),),
            (1, 1, 1, 1, 0),
        ),
        (BIRTH, DIABETES, METFORMIN, ((LATER, "1234-5", "6.2", "%"),), (1, 1, 1, 1, 0)),
        (BIRTH, DIABETES, METFORMIN, ((None, "4548-4", "6.2", "%"),), (1, 1, 1, 1, 0)),
        (BIRTH, DIABETES * 2, METFORMIN * 2, QUALIFYING * 2, (1, 1, 1, 1, 1)),
    ],
)
def test_cohort_eligibility(cohort_db, birth, diagnoses, starts, labs, expected):
    from clinicaflow.cohort import run_cohort

    result = run_cohort(
        cohort_db, seed_snapshot(cohort_db, birth, diagnoses, starts, labs)
    )
    assert (
        result.total_patients,
        result.type2_diabetes,
        result.dated_metformin,
        result.adult_mar1,
        result.qualifying_mar1,
    ) == expected
    assert result.qualifying_mar1 == result.qualifying_feb28


def test_leap_day_ambiguity_and_safe_cli(cohort_db, capsys, monkeypatch):
    from clinicaflow.cohort import run_cohort

    snapshot = seed_snapshot(
        cohort_db,
        date(2004, 2, 29),
        DIABETES,
        ((date(2022, 2, 28), True),),
        ((date(2022, 3, 1), "4548-4", "6", "%"),),
    )
    result = run_cohort(cohort_db, snapshot)
    assert (result.qualifying_mar1, result.qualifying_feb28) == (0, 1)
    monkeypatch.setenv("CLINICAFLOW_DSN", cohort_db)
    assert main(["--cohort", str(snapshot)]) == 0
    output = capsys.readouterr().out
    assert output.count("suppressed") == 6
    assert PRIVATE_PATIENT not in output


def test_report_hides_small_and_marks_unresolved_counts():
    pytest.importorskip("psycopg")
    from clinicaflow.cohort import CohortCounts

    result = CohortCounts(32, 21, 15, 14, 13, 12, 12, 10, 9)
    report = dict(result.report())
    assert (
        report["Aged 18 or over at first metformin"]
        == "requires a leap-day birthday convention"
    )
    assert report["With an HbA1c on a later day"] == "12"
    assert report["With later HbA1c strictly above 5.7%"] == "suppressed"


def test_cli_rejects_invalid_snapshot_without_echoing_it(capsys):
    assert main(["--cohort", PRIVATE_PATIENT]) == 2
    error = capsys.readouterr().err
    assert "valid protected snapshot ID" in error
    assert PRIVATE_PATIENT not in error
