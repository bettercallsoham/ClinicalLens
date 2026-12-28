import csv
import json
import os
import secrets
from pathlib import Path

import pytest

from clinicaflow.dashboard_report import (
    CHECKS,
    adversarial_results,
    build_report,
    write_report,
)
from clinicaflow.identity import Identity
from clinicaflow.sources import SOURCES


def junit_report(path: Path) -> Path:
    content = "<testsuite>" + "".join(f'<testcase name="{case}" />' for case in CHECKS)
    content += (
        '<testcase name="unrelated"><failure>private test output</failure></testcase>'
    )
    path.write_text(content + "</testsuite>", encoding="utf-8")
    return path


def test_report_reads_only_allowlisted_test_status(tmp_path):
    path = junit_report(tmp_path / "outcomes.xml")
    values = adversarial_results(path)
    assert len(values) == 4
    assert {item["status"] for item in values} == {"passed"}
    assert "private test output" not in repr(values)
    assert {item["status"] for item in adversarial_results(None)} == {"not_run"}


def test_report_prioritizes_failure_without_exposing_xml_metadata(tmp_path):
    key = next(iter(CHECKS))
    path = tmp_path / "outcomes.xml"
    path.write_text(
        f'<testsuite><testcase name="{key}" /><testcase name="{key}">'
        '<failure message="private test output" /></testcase></testsuite>',
        encoding="utf-8",
    )
    values = adversarial_results(path)
    assert values[0]["status"] == "failed"
    assert "private test output" not in repr(values)


def sample_csvs(folder: Path) -> None:
    folder.mkdir()
    records = {source.name: [] for source in SOURCES}
    for ordinal in range(12):
        key = f"fixture-private-identifier-{ordinal}"
        records["patients"].append(
            {"Id": key, "BIRTHDATE": "1970-01-01", "FIRST": "private fixture name"}
        )
        records["conditions"].append(
            {"PATIENT": key, "START": "2019-01-01", "CODE": "44054006"}
        )
        records["medications"].append(
            {
                "PATIENT": key,
                "START": "2020-01-01T09:00:00Z",
                "CODE": "860975",
                "DESCRIPTION": "Metformin 500 MG Oral Tablet",
            }
        )
        records["observations"].append(
            {
                "PATIENT": key,
                "DATE": "2020-02-01T09:00:00Z",
                "CODE": "4548-4",
                "VALUE": "6.1" if ordinal < 10 else "5.7",
                "TYPE": "numeric",
                "UNITS": "%",
            }
        )
    for source in SOURCES:
        with (folder / source.filename).open(
            "w", encoding="utf-8", newline=""
        ) as output:
            write = csv.DictWriter(output, fieldnames=source.columns)
            write.writeheader()
            write.writerows(records[source.name])


def protected_pair(dsn, folder):
    from clinicaflow.date_shift import shift_dataset
    from clinicaflow.normalization import normalize
    from clinicaflow.privacy import anonymize
    from clinicaflow.storage import ingest

    original = folder / "original"
    shifted = folder / "shifted"
    sample_csvs(original)
    shift_dataset(original, shifted)
    identity = Identity.from_config(secrets.token_hex(32), "dashboard-export-test")
    snapshots = []
    for dataset in (original, shifted):
        ingested, _ = ingest(dataset, dsn, identity=identity)
        normalization, _, _ = normalize(dsn, ingested)
        snapshots.append(anonymize(dsn, normalization))
    return snapshots


def test_report_exports_actual_pipeline_aggregates(tmp_path):
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to disposable PostgreSQL")
    pytest.importorskip("polars")
    pytest.importorskip("psycopg")
    baseline, shifted = protected_pair(dsn, tmp_path)
    junit = junit_report(tmp_path / "checked.xml")
    report = build_report(dsn, baseline, shifted=shifted, junit=junit)
    assert report["expected_files"] == len(report["files"]) == 4
    assert sum(row["loaded"] for row in report["files"]) == 48
    assert report["cohort"][-1]["count"] == 10
    assert report["date_shift"]["cohort_matches"] is True
    assert report["date_shift"]["changed_metrics"] == 0
    assert report["date_shift"]["before"] == report["date_shift"]["after"] == 10
    output = tmp_path / "report" / "dashboard.json"
    write_report(report, output)
    data = output.read_text(encoding="utf-8")
    assert json.loads(data) == report
    assert "fixture-private-identifier" not in data
    assert "private fixture name" not in data
    assert str(baseline) not in data
