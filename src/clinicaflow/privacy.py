from importlib.resources import files
from uuid import UUID, uuid4

import psycopg

from clinicaflow.config import ConfigurationError
from clinicaflow.identity import IDENTITY_VERSION
from clinicaflow.storage import StorageError, connect_local

PRIVACY_VERSION = "1"

# Closed vocabulary: free-text labels and unreviewed units stay in local staging.
RESEARCH_UNITS = [
    "%",
    "/min",
    "10*3/uL",
    "10*6/uL",
    "Cel",
    "K/uL",
    "U/L",
    "[iU]/L",
    "a",
    "cm",
    "fL",
    "g/L",
    "g/dL",
    "kU/L",
    "kg",
    "kg/m2",
    "mL/min",
    "mL/min/{1.73_m2}",
    "m[IU]/L",
    "mg/dL",
    "mg/g",
    "mm",
    "mm[Hg]",
    "mmol/L",
    "ng/dl",
    "ng/mL",
    "pH",
    "pg",
    "pg/mL",
    "ug/L",
    "ug/dL",
    "units",
    "{#}",
    "{T-score}",
    "{count}",
    "{nominal}",
    "{score}",
]

INSERT_PATIENTS = """
INSERT INTO clinicaflow_research.patients (snapshot_id, patient_id, birth_date)
SELECT %s, identity.patient_id, patient.birth_date
FROM clinicaflow.normalized_patients AS patient
JOIN clinicaflow_private.patient_identities AS identity
  ON identity.run_id = %s AND identity.patient_key = patient.patient_key
WHERE patient.normalization_id = %s
"""

INSERT_CONDITIONS = """
INSERT INTO clinicaflow_research.conditions (snapshot_id, patient_id, diagnosis_code)
SELECT %s, identity.patient_id,
       CASE WHEN clinical.code ~ '^[1-9][0-9]{5,17}$' THEN clinical.code END
FROM clinicaflow.normalized_conditions AS clinical
JOIN clinicaflow_private.patient_identities AS identity
  ON identity.run_id = %s AND identity.patient_key = clinical.patient_key
WHERE clinical.normalization_id = %s
"""

INSERT_MEDICATIONS = """
INSERT INTO clinicaflow_research.medications
    (snapshot_id, patient_id, start_date, drug_code, has_metformin)
SELECT %s, identity.patient_id, clinical.start_date,
       CASE WHEN clinical.code ~ '^[1-9][0-9]{0,7}$' THEN clinical.code END,
       coalesce('metformin' = ANY(clinical.generic_ingredients), false)
FROM clinicaflow.normalized_medications AS clinical
JOIN clinicaflow_private.patient_identities AS identity
  ON identity.run_id = %s AND identity.patient_key = clinical.patient_key
WHERE clinical.normalization_id = %s
"""

INSERT_OBSERVATIONS = """
INSERT INTO clinicaflow_research.observations
    (snapshot_id, patient_id, observation_date, lab_code, numeric_value, unit)
SELECT %s, identity.patient_id, clinical.observation_date, permitted.lab_code,
       CASE WHEN permitted.lab_code IS NOT NULL AND permitted.unit IS NOT NULL
            THEN clinical.numeric_value END,
       permitted.unit
FROM clinicaflow.normalized_observations AS clinical
JOIN clinicaflow_private.patient_identities AS identity
  ON identity.run_id = %s AND identity.patient_key = clinical.patient_key
CROSS JOIN LATERAL (
    SELECT CASE WHEN clinical.code ~ '^[0-9]{1,7}-[0-9]$'
                THEN clinical.code END AS lab_code,
           CASE WHEN clinical.unit = ANY(%s) THEN clinical.unit END AS unit
) AS permitted
WHERE clinical.normalization_id = %s
"""


def anonymize(dsn: str, normalization_id: UUID) -> UUID:
    """Publish exactly one minimized snapshot per source and privacy version."""
    try:
        with connect_local(dsn) as conn:
            with conn.transaction(), conn.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(1936289127)")
                package = files("clinicaflow")
                cursor.execute(package.joinpath("identity.sql").read_text("utf-8"))
                cursor.execute(package.joinpath("privacy.sql").read_text("utf-8"))
            with conn.transaction(), conn.cursor() as cursor:
                return _publish(cursor, normalization_id)
    except psycopg.Error:
        raise StorageError(
            "Could not publish the protected PostgreSQL snapshot."
        ) from None


def _publish(cursor: psycopg.Cursor, normalization_id: UUID) -> UUID:
    run = cursor.execute(
        "SELECT ingestion_run_id FROM clinicaflow.normalization_runs "
        "WHERE normalization_id = %s FOR UPDATE",
        (normalization_id,),
    ).fetchone()
    if run is None:
        raise ConfigurationError("The normalization run does not exist.")
    (ingestion_id,) = run

    existing = cursor.execute(
        "SELECT snapshot_id FROM clinicaflow_private.snapshot_sources "
        "WHERE normalization_id = %s AND privacy_version = %s",
        (normalization_id, PRIVACY_VERSION),
    ).fetchone()
    if existing:
        return existing[0]

    captured = cursor.execute(
        "SELECT 1 FROM clinicaflow_private.identity_runs "
        "WHERE run_id = %s AND identity_version = %s",
        (ingestion_id, IDENTITY_VERSION),
    ).fetchone()
    if captured is None:
        raise ConfigurationError(
            "Re-ingest the source with an identity key and scope, "
            "then normalize that run."
        )
    missing = cursor.execute(
        """
        SELECT 1 FROM clinicaflow.normalized_patients AS patient
        LEFT JOIN clinicaflow_private.patient_identities AS identity
          ON identity.run_id = %s AND identity.patient_key = patient.patient_key
        WHERE patient.normalization_id = %s AND identity.patient_key IS NULL
        LIMIT 1
        """,
        (ingestion_id, normalization_id),
    ).fetchone()
    if missing:
        raise ConfigurationError(
            "The run does not have a complete patient identity mapping."
        )

    snapshot_id = uuid4()
    cursor.execute(
        "INSERT INTO clinicaflow_research.snapshots (snapshot_id, privacy_version) "
        "VALUES (%s, %s)",
        (snapshot_id, PRIVACY_VERSION),
    )
    for statement in (INSERT_PATIENTS, INSERT_CONDITIONS, INSERT_MEDICATIONS):
        cursor.execute(statement, (snapshot_id, ingestion_id, normalization_id))
    cursor.execute(
        INSERT_OBSERVATIONS,
        (snapshot_id, ingestion_id, RESEARCH_UNITS, normalization_id),
    )
    cursor.execute(
        "INSERT INTO clinicaflow_private.snapshot_sources "
        "(normalization_id, privacy_version, snapshot_id) VALUES (%s, %s, %s)",
        (normalization_id, PRIVACY_VERSION, snapshot_id),
    )
    return snapshot_id
