"""Load only the generated synthetic protected snapshot into hosted PostgreSQL."""

import json
import os
from pathlib import Path
from uuid import UUID

import psycopg
from export_hosted_demo import TABLES
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

DDL = """
CREATE SCHEMA IF NOT EXISTS clinicaflow_research;
CREATE TABLE IF NOT EXISTS clinicaflow_research.snapshots (
    snapshot_id uuid PRIMARY KEY, privacy_version text NOT NULL
);
CREATE TABLE IF NOT EXISTS clinicaflow_research.patients (
    snapshot_id uuid NOT NULL REFERENCES clinicaflow_research.snapshots,
    patient_id text NOT NULL, birth_date date,
    PRIMARY KEY (snapshot_id, patient_id)
);
CREATE TABLE IF NOT EXISTS clinicaflow_research.conditions (
    snapshot_id uuid NOT NULL, patient_id text NOT NULL, diagnosis_code text,
    FOREIGN KEY (snapshot_id, patient_id)
        REFERENCES clinicaflow_research.patients
);
CREATE TABLE IF NOT EXISTS clinicaflow_research.medications (
    snapshot_id uuid NOT NULL, patient_id text NOT NULL, start_date date,
    drug_code text, has_metformin boolean NOT NULL,
    FOREIGN KEY (snapshot_id, patient_id)
        REFERENCES clinicaflow_research.patients
);
CREATE TABLE IF NOT EXISTS clinicaflow_research.observations (
    snapshot_id uuid NOT NULL, patient_id text NOT NULL, observation_date date,
    lab_code text, numeric_value numeric, unit text,
    FOREIGN KEY (snapshot_id, patient_id)
        REFERENCES clinicaflow_research.patients
);
"""

GRANTS = (
    "GRANT USAGE ON SCHEMA clinicaflow_research TO clinicaflow_api",
    "GRANT SELECT (snapshot_id) ON clinicaflow_research.snapshots TO clinicaflow_api",
    "GRANT SELECT (snapshot_id, patient_id, diagnosis_code) "
    "ON clinicaflow_research.conditions TO clinicaflow_api",
    "GRANT SELECT (snapshot_id, patient_id, drug_code, has_metformin) "
    "ON clinicaflow_research.medications TO clinicaflow_api",
    "GRANT SELECT (snapshot_id, patient_id, lab_code, unit, numeric_value) "
    "ON clinicaflow_research.observations TO clinicaflow_api",
)


def main() -> None:
    path = Path("frontend/demo/protected.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    snapshot = UUID(payload["snapshot_id"])
    if payload.get("source") != "synthetic" or set(payload["rows"]) != set(TABLES):
        raise ValueError("Hosted demo accepts only the generated synthetic snapshot.")
    if len(payload["rows"]["patients"]) > 100:
        raise ValueError("Synthetic demo exceeds its patient limit.")
    for table, records in payload["rows"].items():
        if any(str(record[0]) != str(snapshot) for record in records):
            raise ValueError(f"Unexpected snapshot in {table}.")

    dsn = os.environ["CLINICAFLOW_DEMO_ADMIN_DSN"]
    password = os.environ["CLINICAFLOW_DEMO_API_PASSWORD"]
    if not password.strip():
        raise ValueError("CLINICAFLOW_DEMO_API_PASSWORD must not be blank.")
    options = conninfo_to_dict(dsn)
    if not options.get("host") or options.get("sslmode") not in {
        "require",
        "verify-ca",
        "verify-full",
    }:
        raise ValueError("Use a hosted PostgreSQL DSN with sslmode=require.")
    with psycopg.connect(dsn, connect_timeout=10, prepare_threshold=None) as connection:
        with connection.transaction():
            for statement in DDL.strip().split(";"):
                if statement.strip():
                    connection.execute(statement)
            connection.execute("REVOKE ALL ON SCHEMA clinicaflow_research FROM PUBLIC")
            for table in TABLES:
                connection.execute(
                    sql.SQL("REVOKE ALL ON clinicaflow_research.{} FROM PUBLIC").format(
                        sql.Identifier(table)
                    )
                )
            exists = connection.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = 'clinicaflow_api'"
            ).fetchone()
            if exists:
                connection.execute(
                    sql.SQL("ALTER ROLE clinicaflow_api PASSWORD {}").format(
                        sql.Literal(password)
                    )
                )
            else:
                connection.execute(
                    sql.SQL("CREATE ROLE clinicaflow_api LOGIN PASSWORD {}").format(
                        sql.Literal(password)
                    )
                )
            present = connection.execute(
                "SELECT 1 FROM clinicaflow_research.snapshots WHERE snapshot_id = %s",
                (snapshot,),
            ).fetchone()
            if not present:
                for table, columns in TABLES.items():
                    values = payload["rows"][table]
                    if not values:
                        continue
                    query = sql.SQL(
                        "INSERT INTO clinicaflow_research.{} ({}) VALUES ({})"
                    ).format(
                        sql.Identifier(table),
                        sql.SQL(", ").join(map(sql.Identifier, columns)),
                        sql.SQL(", ").join(sql.Placeholder() * len(columns)),
                    )
                    with connection.cursor() as cursor:
                        cursor.executemany(query, values)
            for statement in GRANTS:
                connection.execute(statement)
    print(f"Hosted synthetic snapshot ready: {snapshot}")


if __name__ == "__main__":
    main()
