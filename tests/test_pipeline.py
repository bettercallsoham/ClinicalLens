import json
import os
import secrets
from pathlib import Path

import pytest
from test_dashboard_report import junit_report, sample_csvs

from clinicaflow.pipeline import main


def test_pipeline_requires_configuration(tmp_path, monkeypatch, capsys):
    source = tmp_path / "data"
    sample_csvs(source)
    monkeypatch.chdir(tmp_path)
    for name in (
        "CLINICAFLOW_DSN",
        "CLINICAFLOW_IDENTITY_KEY",
        "CLINICAFLOW_IDENTITY_SCOPE",
    ):
        monkeypatch.delenv(name, raising=False)
    assert main(["--data-dir", str(source)]) == 2
    assert (
        "Set a local PostgreSQL DSN, identity key, and scope."
        in capsys.readouterr().out
    )
    assert not Path("artifacts").exists()


def test_full_pipeline_writes_report_and_configures_the_api(
    tmp_path, monkeypatch, capsys
):
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to disposable local PostgreSQL.")
    pytest.importorskip("polars")
    pytest.importorskip("psycopg")
    from clinicaflow.query_api_store import QueryStore

    source = tmp_path / "data"
    sample_csvs(source)
    junit = junit_report(tmp_path / "checks.xml")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLINICAFLOW_DSN", dsn)
    monkeypatch.setenv("CLINICAFLOW_API_DSN", dsn)
    monkeypatch.setenv("CLINICAFLOW_IDENTITY_KEY", secrets.token_hex(32))
    monkeypatch.setenv("CLINICAFLOW_IDENTITY_SCOPE", "pipeline-test")
    monkeypatch.delenv("CLINICAFLOW_SNAPSHOT_ID", raising=False)
    assert (
        main(["--data-dir", str(source), "--junit", str(junit), "--verify-shift"]) == 0
    )
    output = capsys.readouterr().out
    assert "Qualifying patients: 10" in output
    assert "Date-shift cohort verification passed." in output

    report = json.loads(Path("artifacts/dashboard.json").read_text(encoding="utf-8"))
    assert report["cohort"][-1]["count"] == 10
    assert report["date_shift"]["cohort_matches"] is True
    query = QueryStore.from_environment()
    assert str(query.snapshot_id) == Path("artifacts/snapshot.id").read_text().strip()
    assert query.drug("metformin") == 12
