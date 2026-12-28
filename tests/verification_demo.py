"""Export clean and malformed synthetic fixtures for the dashboard demo."""

import csv
import os
import secrets
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from uuid import uuid4

from test_dashboard_report import sample_csvs

from clinicaflow.dashboard_report import build_report, write_report
from clinicaflow.identity import Identity
from clinicaflow.pipeline import _publish
from clinicaflow.storage import connect_local

MALFORMED_ROWS = {
    "conditions.csv": ({"PATIENT": "absent-synthetic-patient"},),
    "observations.csv": (
        {"UNITS": "mmol/mol", "VALUE": "48"},
        {"DATE": "2020-02-30T09:00:00Z"},
    ),
}


def append_fixture_rows(folder: Path) -> None:
    for filename, changes in MALFORMED_ROWS.items():
        path = folder / filename
        with path.open(newline="", encoding="utf-8") as source:
            row = next(csv.DictReader(source))
        with path.open("a", newline="", encoding="utf-8") as target:
            writer = csv.DictWriter(target, fieldnames=list(row))
            writer.writerows(row | change for change in changes)


def main() -> int:
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    dsn = os.environ.get("CLINICAFLOW_DSN")
    if not dsn:
        print("Set CLINICAFLOW_DSN to the local PostgreSQL owner connection.")
        return 2

    identity = Identity.from_config(secrets.token_hex(32), "verification-demo")
    database = "clinicaflow_demo_" + uuid4().hex
    database_name = sql.Identifier(database)
    artifacts = Path("artifacts")
    artifacts.mkdir(exist_ok=True)
    try:
        reports = {}
        with connect_local(make_conninfo(dsn, dbname="postgres")) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(database_name))
            try:
                demo_dsn = make_conninfo(dsn, dbname=database)
                with TemporaryDirectory(
                    dir=artifacts, prefix="verification-demo-"
                ) as temp:
                    clean = Path(temp) / "clean"
                    malformed = Path(temp) / "malformed"
                    sample_csvs(clean)
                    copytree(clean, malformed)
                    append_fixture_rows(malformed)
                    for label, folder in (("clean", clean), ("malformed", malformed)):
                        snapshot = _publish(
                            folder, demo_dsn, identity, label.capitalize()
                        )
                        reports[label] = build_report(demo_dsn, snapshot)
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(database_name))

        for label, report in reports.items():
            write_report(report, artifacts / f"verification-{label}.json")
    except (OSError, RuntimeError, ValueError, psycopg.Error):
        print(
            "Could not export the synthetic comparison. "
            "Check local database and artifact permissions."
        )
        return 2
    print("Synthetic verification reports exported.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
