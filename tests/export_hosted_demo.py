"""Generate a synthetic dashboard report and protected rows for hosted seeding."""

import json
import os
import secrets
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from uuid import uuid4

from psycopg import sql
from psycopg.conninfo import make_conninfo
from test_dashboard_report import sample_csvs
from verification_demo import append_fixture_rows

from clinicaflow.dashboard_report import build_report, write_report
from clinicaflow.date_shift import shift_dataset
from clinicaflow.identity import Identity
from clinicaflow.pipeline import _publish
from clinicaflow.storage import connect_local

TABLES = {
    "snapshots": ("snapshot_id", "privacy_version"),
    "patients": ("snapshot_id", "patient_id", "birth_date"),
    "conditions": ("snapshot_id", "patient_id", "diagnosis_code"),
    "medications": (
        "snapshot_id",
        "patient_id",
        "start_date",
        "drug_code",
        "has_metformin",
    ),
    "observations": (
        "snapshot_id",
        "patient_id",
        "observation_date",
        "lab_code",
        "numeric_value",
        "unit",
    ),
}


def main() -> None:
    dsn = os.environ["CLINICAFLOW_DSN"]
    database = "clinicaflow_export_" + uuid4().hex
    output = Path("frontend/demo")
    identity = Identity.from_config(secrets.token_hex(32), "hosted-synthetic-demo")
    with connect_local(make_conninfo(dsn, dbname="postgres")) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        try:
            demo_dsn = make_conninfo(dsn, dbname=database)
            with TemporaryDirectory(
                dir="artifacts", prefix="hosted-demo-"
            ) as temporary:
                clean = Path(temporary) / "clean"
                shifted = Path(temporary) / "shifted"
                malformed = Path(temporary) / "malformed"
                sample_csvs(clean)
                copytree(clean, malformed)
                append_fixture_rows(malformed)
                shift_dataset(clean, shifted)
                original = _publish(clean, demo_dsn, identity, "Synthetic")
                replay = _publish(shifted, demo_dsn, identity, "Shifted")
                broken = _publish(malformed, demo_dsn, identity, "Malformed")
                report = build_report(
                    demo_dsn,
                    original,
                    shifted=replay,
                    junit=Path("artifacts/adversarial.xml")
                    if Path("artifacts/adversarial.xml").exists()
                    else None,
                )
                comparison = {
                    "verification-clean.json": build_report(demo_dsn, original),
                    "verification-malformed.json": build_report(demo_dsn, broken),
                }
                rows = {}
                with connect_local(demo_dsn) as connection:
                    for table, columns in TABLES.items():
                        fields = sql.SQL(", ").join(map(sql.Identifier, columns))
                        query = sql.SQL(
                            "SELECT {} FROM clinicaflow_research.{} "
                            "WHERE snapshot_id = %s"
                        ).format(fields, sql.Identifier(table))
                        rows[table] = [
                            list(record)
                            for record in connection.execute(query, (original,))
                        ]
        finally:
            admin.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                    sql.Identifier(database)
                )
            )
    output.mkdir(exist_ok=True)
    write_report(report, output / "dashboard.json")
    for filename, result in comparison.items():
        write_report(result, output / filename)
    (output / "protected.json").write_text(
        json.dumps(
            {"source": "synthetic", "snapshot_id": str(original), "rows": rows},
            default=str,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Synthetic hosted snapshot: {original}")


if __name__ == "__main__":
    main()
