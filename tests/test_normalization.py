import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from clinicaflow.cli import main
from clinicaflow.quality import Rules, generic_drug


def test_written_day_and_invalid_interval():
    rules = Rules()
    assert rules.day("start", "2020-01-01T23:00:00-05:00") == date(2020, 1, 1)
    assert rules.day("date", "2021-02-29") is None
    assert rules.day("date", "2020-01-01T12:00:00+00:99") is None
    assert rules.end_day("stop", "2019-12-31", date(2020, 1, 1)) is None
    assert rules.changes == [
        ("start", "written_calendar_day"),
        ("date", "invalid_date"),
        ("date", "invalid_date"),
        ("stop", "reversed_interval"),
    ]


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        (
            "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
            ("metformin",),
        ),
        ("Glucophage XR 500 MG Oral Tablet", ("metformin",)),
        (
            "metformin 500 MG / sitagliptin 50 MG Oral Tablet",
            ("metformin", "sitagliptin"),
        ),
        ("50 ML furosemide 10 MG/ML Injection", ("furosemide",)),
        ("Norinyl 1+50 28 Day Pack", ("mestranol", "norethindrone")),
        ("Unknown 28 Day Pack", None),
    ],
)
def test_drug_ingredients(label, expected):
    assert generic_drug(label) == expected


def test_lab_units_numeric_types_and_blank():
    rules = Rules()
    assert rules.lab("10834-0", "numeric", "0.70", "g/dL", None) == (
        Decimal("7"),
        "g/L",
        None,
    )
    assert rules.lab("4548-4", "numeric", "5.7", "%", None) == (
        Decimal("5.7"),
        "%",
        None,
    )
    assert rules.lab("4548-4", "numeric", "6.1", "mmol/mol", "mmol/mol") == (
        None,
        None,
        None,
    )
    assert rules.lab("4548-4", "text", "6.1", "%", None) == (None, None, None)
    assert rules.lab("33914-3", "numeric", "30", "mL/min", None) == (None, None, None)
    assert rules.lab("99999-9", "numeric", "1", "mg/L", "mg/L") == (
        Decimal("1"),
        "mg/L",
        None,
    )
    assert rules.lab("99999-9", "numeric", "1", "mg/L", None) == (None, None, None)
    assert rules.lab("other", "text", "some text", "", None) == (
        None,
        None,
        "some text",
    )
    assert rules.number("cost", "NaN") is None
    assert rules.number("cost", "1e99999999999999999999999999999999") is None
    assert rules.dispenses("1.5") is None
    assert ("unit", "converted_unit") in rules.changes
    assert ("unit", "unresolved_unit") in rules.changes
    assert ("value", "invalid_observation_type") in rules.changes
    assert ("unit", "missing_value") in rules.changes


def test_normalize_invalid_id_omits_input(capsys):
    assert main(["--normalize", "private-marker"]) == 2
    output = capsys.readouterr().err
    assert "valid ingestion run ID" in output
    assert "private-marker" not in output


def test_postgres_normalization_and_idempotent_rerun():
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to a disposable PostgreSQL database")
    pytest.importorskip("psycopg")
    from clinicaflow.normalization import normalize
    from clinicaflow.storage import _copy, connect_local

    run_id = uuid4()
    with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
        cursor.execute(
            (Path(__file__).parents[1] / "src/clinicaflow/schema.sql").read_text(
                "utf-8"
            )
        )
        cursor.execute(
            "INSERT INTO clinicaflow.ingestion_runs (run_id, started_at, status) "
            "VALUES (%s, now(), 'completed')",
            (run_id,),
        )
        _copy(
            cursor,
            "patients",
            (
                "run_id",
                "source_record",
                "patient_key",
                "birthdate_raw",
                "deathdate_raw",
            ),
            [(run_id, 2, 2, "1980-01-01", "")],
        )
        _copy(
            cursor,
            "medications",
            (
                "run_id",
                "source_record",
                "patient_key",
                "start_raw",
                "stop_raw",
                "payer_key",
                "encounter_key",
                "code_raw",
                "description_raw",
                "base_cost_raw",
                "payer_coverage_raw",
                "dispenses_raw",
                "totalcost_raw",
                "reasoncode_raw",
                "reasondescription_raw",
            ),
            [
                (
                    run_id,
                    2,
                    2,
                    "2020-01-01T23:45:00-05:00",
                    "2019-12-31",
                    None,
                    None,
                    "860975",
                    "Metformin 500 MG Oral Tablet",
                    "thing-not-a-number",
                    "",
                    "2",
                    "12.25",
                    "",
                    "",
                )
            ],
        )
        _copy(
            cursor,
            "observations",
            (
                "run_id",
                "source_record",
                "patient_key",
                "date_raw",
                "encounter_key",
                "code_raw",
                "description_raw",
                "value_raw",
                "units_raw",
                "type_raw",
            ),
            [
                (
                    run_id,
                    2,
                    2,
                    "2020-01-02",
                    None,
                    "4548-4",
                    "",
                    "6.20",
                    "%",
                    "numeric",
                ),
                (
                    run_id,
                    3,
                    2,
                    "2020-01-02",
                    None,
                    "4548-4",
                    "",
                    "6.20",
                    "%",
                    "numeric",
                ),
                (
                    run_id,
                    4,
                    2,
                    "2020-01-03",
                    None,
                    "4548-4",
                    "",
                    "6.22",
                    "mg/L",
                    "numeric",
                ),
            ],
        )
    normalized, counts, effects = normalize(dsn, run_id)
    assert normalize(dsn, run_id) == (normalized, counts, effects)
    assert ("observations.csv", 3, 2, 1) in counts
    assert ("observations.csv", "exact_duplicate", 1) in effects
    assert ("observations.csv", "unresolved_unit", 1) in effects
    assert ("medications.csv", "missing_value", 1) in effects
    with connect_local(dsn) as conn:
        assert conn.execute(
            "SELECT start_date, stop_date, generic_ingredients, base_cost, dispenses "
            "FROM clinicaflow.normalized_medications WHERE normalization_id = %s",
            (normalized,),
        ).fetchone() == (date(2020, 1, 1), None, ["metformin"], None, 2)
        assert conn.execute(
            "SELECT source_record, numeric_value, unit "
            "FROM clinicaflow.normalized_observations "
            "WHERE normalization_id = %s ORDER BY source_record",
            (normalized,),
        ).fetchall() == [(2, Decimal("6.20"), "%"), (4, None, None)]
        assert conn.execute(
            "SELECT count(*) FROM clinicaflow.observations WHERE run_id = %s", (run_id,)
        ).fetchone() == (3,)
