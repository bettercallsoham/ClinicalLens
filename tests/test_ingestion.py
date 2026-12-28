import csv
import os
from pathlib import Path

import pytest

from clinicaflow.cli import main
from clinicaflow.sources import SOURCES, InputFileError, read_batches


def test_ingest_requires_dsn(tmp_path, monkeypatch, capsys):
    for name in ("patients", "conditions", "medications", "observations"):
        (tmp_path / f"{name}.csv").touch()
    monkeypatch.delenv("CLINICAFLOW_DSN", raising=False)
    assert main(["--data-dir", str(tmp_path), "--ingest"]) == 2
    assert "Set CLINICAFLOW_DSN" in capsys.readouterr().err


@pytest.fixture
def loader():
    pytest.importorskip("polars")
    pytest.importorskip("psycopg")
    from clinicaflow import ingestion, storage

    return ingestion, storage


def write_source(directory: Path, source, rows=()):
    with (directory / source.filename).open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=source.columns)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def sources(tmp_path):
    rows = {
        "patients": [
            {"Id": "TEST-A", "BIRTHDATE": "2000-01-01", "FIRST": "Private Marker"},
            {"Id": "TEST-A", "BIRTHDATE": "2001-01-01"},
            {"Id": "", "BIRTHDATE": "2002-01-01"},
        ],
        "conditions": [
            {"PATIENT": "TEST-A", "ENCOUNTER": "case-one", "CODE": "44054006"},
            {"PATIENT": "UNKNOWN-PRIVATE", "CODE": "44054006"},
            {"PATIENT": "TEST-A", "CODE": "  "},
        ],
        "medications": [
            {
                "PATIENT": "TEST-A",
                "ENCOUNTER": "case-one",
                "PAYER": "source-payer",
                "CODE": "860975",
            },
        ],
        "observations": [
            {
                "PATIENT": "TEST-A",
                "CODE": "4548-4",
                "VALUE": "6.5",
                "DESCRIPTION": "first line\nsecond line",
            },
            {"PATIENT": "TEST-A", "CODE": "4548-4", "VALUE": "bad\x00value"},
        ],
    }
    for source in SOURCES:
        write_source(tmp_path, source, rows[source.name])
    with (tmp_path / "observations.csv").open("a", encoding="utf-8") as file:
        file.write("wrong,width\n")
    return tmp_path


def test_batch_validation_and_lineage(loader, sources, monkeypatch):
    ingestion, _ = loader
    monkeypatch.setattr("clinicaflow.sources.BATCH_ROWS", 1)
    validator = ingestion.BatchValidator()
    valid, rejects = {}, {}
    for source in SOURCES:
        valid[source.name], rejects[source.name] = [], []
        for batch in read_batches(sources, source):
            result = validator.validate(source, batch)
            valid[source.name].extend(result.rows)
            rejects[source.name].extend(result.rejected)
    assert valid["patients"] == [(2, 2, "2000-01-01", "")]
    assert rejects["patients"] == [
        (3, "duplicate_patient_key"),
        (4, "missing_patient_key"),
    ]
    assert rejects["conditions"] == [(3, "unknown_patient"), (4, "missing_code")]
    assert rejects["observations"] == [(3, "nul_character"), (4, "invalid_field_count")]
    assert valid["conditions"][0][4] == valid["medications"][0][5] != "case-one"
    assert valid["observations"][0][5] == "first line\nsecond line"


def test_empty_patient_file_classifies_children_as_unknown(loader, sources):
    ingestion, _ = loader
    patient, condition, *_ = SOURCES
    write_source(sources, patient)
    validator = ingestion.BatchValidator()
    assert list(read_batches(sources, patient)) == []
    (batch,) = read_batches(sources, condition)
    result = validator.validate(condition, batch)
    assert result.rows == []
    assert result.rejected == [
        (2, "unknown_patient"),
        (3, "unknown_patient"),
        (4, "missing_code"),
    ]


def test_bad_header_and_csv_errors_omit_raw_values(sources):
    source = SOURCES[0]
    path = sources / source.filename
    path.write_text("private-header\n", encoding="utf-8")
    with pytest.raises(InputFileError, match="record 1: invalid_header") as error:
        list(read_batches(sources, source))
    assert "private-header" not in str(error.value)

    write_source(sources, source)
    with path.open("a", encoding="utf-8") as file:
        file.write('"unfinished private field')
    with pytest.raises(InputFileError, match="record 2: invalid_csv_framing") as error:
        list(read_batches(sources, source))
    assert "unfinished private field" not in str(error.value)


def test_invalid_utf8_keeps_following_records(sources):
    source = SOURCES[-1]
    write_source(sources, source)
    path = sources / source.filename
    with path.open("ab") as file:
        file.write(
            b"2020-01-01,TEST-A,case,4548-4,bad \xff,6.3,%,numeric\n"
            b"2020-01-02,TEST-A,case,4548-4,valid,6.3,%,numeric\n"
        )
    (batch,) = read_batches(sources, source)
    assert batch.rejected == [(2, "invalid_utf8")]
    assert [row[0] for row in batch.rows] == [3]


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://192.0.2.1/db",
        "host=localhost hostaddr=192.0.2.1",
        "service=unknown",
        "host=localhost,192.0.2.1",
    ],
)
def test_ingestion_refuses_nonlocal_connections(dsn):
    pytest.importorskip("psycopg")
    from clinicaflow import storage
    from clinicaflow.config import ConfigurationError

    with pytest.raises(ConfigurationError, match="must target local PostgreSQL"):
        storage.connect_local(dsn)


@pytest.mark.adversarial
def test_postgres_ingestion_and_failed_run_rollback(loader, sources):
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to a disposable PostgreSQL database")
    _, storage = loader

    run_id, result = storage.ingest(sources, dsn)
    assert [(row.seen, row.loaded, row.rejected) for row in result] == [
        (3, 1, 2),
        (3, 1, 2),
        (1, 1, 0),
        (3, 1, 2),
    ]
    retry_id, _ = storage.ingest(sources, dsn)
    assert retry_id != run_id

    with storage.connect_local(dsn) as conn:
        rows = conn.execute(
            """
            SELECT source_file, source_record, reason
            FROM clinicaflow.ingestion_rejections
            WHERE run_id = %s
            ORDER BY source_file, source_record
            """,
            (run_id,),
        ).fetchall()
        assert rows == [
            ("conditions.csv", 3, "unknown_patient"),
            ("conditions.csv", 4, "missing_code"),
            ("observations.csv", 3, "nul_character"),
            ("observations.csv", 4, "invalid_field_count"),
            ("patients.csv", 3, "duplicate_patient_key"),
            ("patients.csv", 4, "missing_patient_key"),
        ]
        last_source = sources / "observations.csv"
        with last_source.open("a", encoding="utf-8") as file:
            file.write('"private and unclosed')
        with pytest.raises(InputFileError, match="invalid_csv_framing"):
            storage.ingest(sources, dsn)
        failure = conn.execute(
            """
            SELECT run_id, failure_file, failure_record, failure_reason
            FROM clinicaflow.ingestion_runs
            WHERE status = 'failed'
            ORDER BY finished_at DESC
            LIMIT 1
            """
        ).fetchone()
        assert failure[1:] == ("observations.csv", 5, "invalid_csv_framing")
        for table in (
            "patients",
            "conditions",
            "medications",
            "observations",
            "ingestion_rejections",
            "ingestion_files",
        ):
            from psycopg import sql

            query = sql.SQL("SELECT count(*) FROM {} WHERE run_id = %s").format(
                sql.Identifier("clinicaflow", table)
            )
            assert conn.execute(query, (failure[0],)).fetchone() == (0,)
        assert conn.execute(
            "SELECT count(*) FROM clinicaflow.observations WHERE run_id = %s",
            (run_id,),
        ).fetchone() == (1,)
