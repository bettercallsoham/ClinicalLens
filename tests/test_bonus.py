import csv
import os
import secrets
from datetime import date
from importlib.resources import files
from uuid import uuid4

import pytest

from clinicaflow.config import ConfigurationError
from clinicaflow.date_shift import DATE_COLUMNS, shift_dataset, verify_shift
from clinicaflow.identity import Identity
from clinicaflow.quality_diff import compare_runs
from clinicaflow.sources import SOURCES

SYNTHETIC = "leap-day-patient"


@pytest.fixture
def bonus_source(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    cases = {
        "patients": [
            {"Id": SYNTHETIC, "BIRTHDATE": "2004-02-29", "DEATHDATE": "2050-03-02"}
        ],
        "conditions": [
            {
                "PATIENT": SYNTHETIC,
                "START": "2020-01-02",
                "STOP": "2020-01-03",
                "CODE": "44054006",
                "DESCRIPTION": "Diabetes",
            },
        ],
        "medications": [
            {
                "PATIENT": SYNTHETIC,
                "START": "2022-02-28T23:45:00-05:00",
                "STOP": "2022-03-02T08:00:00Z",
                "CODE": "860975",
                "DESCRIPTION": "Metformin 500 MG Oral Tablet",
            },
        ],
        "observations": [
            {
                "PATIENT": SYNTHETIC,
                "DATE": "2022-03-01T02:01:00Z",
                "CODE": "4548-4",
                "TYPE": "numeric",
                "VALUE": "6.2",
                "UNITS": "%",
            },
            {"PATIENT": SYNTHETIC, "DATE": "2022-02-30", "CODE": "4548-4"},
            {"PATIENT": "unknown", "DATE": "2022-03-01", "CODE": "4548-4"},
        ],
    }
    for source in SOURCES:
        with (root / source.filename).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=source.columns)
            writer.writeheader()
            writer.writerows(cases[source.name])
    return root


def read_csv(folder, filename):
    with (folder / filename).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_shift_is_reproducible_and_preserves_written_dates(bonus_source, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    before = {s.filename: (bonus_source / s.filename).read_bytes() for s in SOURCES}
    result = shift_dataset(bonus_source, first, "reproducible")
    assert shift_dataset(bonus_source, second, "reproducible") == result
    assert result.patients == 1
    assert dict(result.shifted_cells) == {
        "patients.csv": 2,
        "conditions.csv": 2,
        "medications.csv": 2,
        "observations.csv": 1,
    }
    differences = set()
    for source in SOURCES:
        filename = source.filename
        assert (bonus_source / filename).read_bytes() == before[filename]
        assert (first / filename).read_bytes() == (second / filename).read_bytes()
        original, shifted = read_csv(bonus_source, filename), read_csv(first, filename)
        assert len(original) == len(shifted)
        for index, (old, new) in enumerate(zip(original, shifted, strict=True)):
            if index:
                assert old == new
                continue
            for field in old:
                if field in DATE_COLUMNS[source.name]:
                    assert old[field][4:] == new[field][4:]
                    span = date.fromisoformat(new[field][:10]) - date.fromisoformat(
                        old[field][:10]
                    )
                    differences.add(span.days)
                else:
                    assert old[field] == new[field]
    assert differences in ({146097}, {-146097})


def test_shift_refuses_existing_or_nested_output(bonus_source, tmp_path):
    output = tmp_path / "existing"
    output.mkdir()
    sentinel = output / "sentinel"
    sentinel.write_text("keep", encoding="utf-8")
    for location in (output, bonus_source / "nested"):
        with pytest.raises(ConfigurationError, match="new output folder"):
            shift_dataset(bonus_source, location)
    assert sentinel.read_text(encoding="utf-8") == "keep"


@pytest.fixture
def bonus_db():
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip(
            "Set CLINICAFLOW_TEST_DSN to a disposable local PostgreSQL database"
        )
    pytest.importorskip("psycopg")
    return dsn


def test_quality_diff_counts_rules_and_zero_fills_absent_metrics(bonus_db):
    from clinicaflow.storage import connect_local

    ingest1, ingest2, before, after = (uuid4() for _ in range(4))
    package = files("clinicaflow")
    with connect_local(bonus_db) as conn, conn.transaction(), conn.cursor() as cursor:
        for name in ("schema.sql", "normalization.sql"):
            cursor.execute(package.joinpath(name).read_text("utf-8"))
        cursor.executemany(
            "INSERT INTO clinicaflow.ingestion_runs (run_id, started_at, status) "
            "VALUES (%s, now(), 'completed')",
            [(ingest1,), (ingest2,)],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow.ingestion_files "
            "VALUES (%s, 'observations.csv', 2, %s, %s)",
            [(ingest1, 1, 1), (ingest2, 2, 0)],
        )
        cursor.execute(
            "INSERT INTO clinicaflow.ingestion_rejections "
            "VALUES (%s, 'observations.csv', 3, 'unknown_patient')",
            (ingest1,),
        )
        cursor.executemany(
            "INSERT INTO clinicaflow.normalization_runs "
            "(normalization_id, ingestion_run_id, rule_version) VALUES (%s, %s, %s)",
            [(before, ingest1, "old"), (after, ingest2, "new")],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow.normalization_files "
            "VALUES (%s, 'observations.csv', %s, %s, 0)",
            [(before, 1, 1), (after, 2, 2)],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow.normalization_audit "
            "VALUES (%s, 'observations.csv', 2, %s, 'missing_value')",
            [(after, "value"), (after, "unit")],
        )
    old, new, changes = compare_runs(bonus_db, before, after)
    assert (old, new) == ("old", "new")
    keyed = {
        (row.stage, row.metric): (row.before, row.after, row.delta) for row in changes
    }
    assert keyed["ingestion", "rows_loaded"] == (1, 2, 1)
    assert keyed["ingestion_rule", "unknown_patient"] == (1, 0, -1)
    assert keyed["normalization_rule", "missing_value"] == (0, 1, 1)
    assert all(row.delta == 0 for row in compare_runs(bonus_db, before, before)[2])
    with pytest.raises(ConfigurationError, match="does not exist"):
        compare_runs(bonus_db, before, uuid4())


def test_end_to_end_shift_preserves_both_birthday_conventions(
    bonus_source, bonus_db, tmp_path
):
    pytest.importorskip("polars")
    identity = Identity.from_config(secrets.token_hex(32), "shift-test")
    output = tmp_path / "shifted"
    shift_dataset(bonus_source, output)
    before, after = verify_shift(bonus_source, output, bonus_db, identity)
    assert before == after
    assert (after.qualifying_mar1, after.qualifying_feb28) == (0, 1)
