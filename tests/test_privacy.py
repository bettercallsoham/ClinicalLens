import hashlib
import os
from decimal import Decimal
from importlib.resources import files
from uuid import uuid4

import pytest

from clinicaflow.cli import main
from clinicaflow.config import ConfigurationError
from clinicaflow.identity import Identity

SOURCE_ID = "fake-private-patient"
SECRET = hashlib.sha256(b"Phase 4 test fixture").hexdigest()


def test_pseudonyms_are_repeatable_and_scope_separated():
    identity = Identity.from_config(SECRET, "fixture")
    recreated = Identity.from_config(SECRET.upper(), "fixture")
    assert identity.patient_id(SOURCE_ID) == recreated.patient_id(SOURCE_ID)
    assert identity.patient_id(SOURCE_ID) != identity.patient_id(SOURCE_ID.upper())
    assert identity.patient_id(SOURCE_ID) != Identity.from_config(
        SECRET, "other"
    ).patient_id(SOURCE_ID)
    assert identity.patient_id(SOURCE_ID) != Identity.from_config(
        SECRET[::-1], "fixture"
    ).patient_id(SOURCE_ID)
    assert SECRET not in repr(identity)
    assert SOURCE_ID not in identity.patient_id(SOURCE_ID)


def test_identity_configuration_requires_both_without_echoing_secrets():
    assert Identity.from_config(None, None) is None
    with pytest.raises(ConfigurationError, match="64 hex") as error:
        Identity.from_config("private-not-a-valid-key", "fixture")
    assert "private-not-a-valid-key" not in str(error.value)
    with pytest.raises(ConfigurationError, match="CLINICAFLOW_IDENTITY_SCOPE") as error:
        Identity.from_config(SECRET, None)
    assert SECRET not in str(error.value)


def test_anonymize_cli_hides_invalid_input(capsys):
    assert main(["--anonymize", SOURCE_ID]) == 2
    output = capsys.readouterr().err
    assert "valid normalization run ID" in output
    assert SOURCE_ID not in output


def seed_run(dsn, identity, order, *, missing_mapping=False):
    from clinicaflow.normalization import normalize
    from clinicaflow.storage import _copy, _store_identities, connect_local

    run_id = uuid4()
    keys = {source: ordinal for ordinal, source in enumerate(order, start=2)}
    target = keys[SOURCE_ID]
    with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
        package = files("clinicaflow")
        cursor.execute(package.joinpath("schema.sql").read_text("utf-8"))
        cursor.execute(package.joinpath("identity.sql").read_text("utf-8"))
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
            (
                (
                    run_id,
                    key,
                    key,
                    "1980-01-01" if source == SOURCE_ID else "1970-01-01",
                    "",
                )
                for source, key in keys.items()
            ),
        )
        if identity is not None:
            if missing_mapping:
                del keys[SOURCE_ID]
            _store_identities(cursor, run_id, identity, keys)
        _copy(
            cursor,
            "conditions",
            (
                "run_id",
                "source_record",
                "patient_key",
                "start_raw",
                "stop_raw",
                "encounter_key",
                "code_raw",
                "description_raw",
            ),
            [(run_id, 2, target, "2020-01-01", "", SOURCE_ID, "44054006", SOURCE_ID)],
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
                    target,
                    "2020-01-02",
                    "",
                    SOURCE_ID,
                    SOURCE_ID,
                    "860975",
                    "Metformin 500 MG Oral Tablet",
                    "",
                    "",
                    "",
                    "",
                    "",
                    SOURCE_ID,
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
                    target,
                    "2020-01-03",
                    None,
                    "4548-4",
                    SOURCE_ID,
                    "6.2",
                    "%",
                    "numeric",
                ),
                (
                    run_id,
                    3,
                    target,
                    "2020-01-04",
                    None,
                    "2345-7",
                    "",
                    "6",
                    SOURCE_ID,
                    "numeric",
                ),
                (
                    run_id,
                    4,
                    target,
                    "2020-01-05",
                    None,
                    "55555-5",
                    "",
                    SOURCE_ID,
                    "",
                    "text",
                ),
            ],
        )
    return normalize(dsn, run_id)[0]


@pytest.fixture
def privacy_db():
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to a disposable PostgreSQL database")
    pytest.importorskip("psycopg")
    return dsn


def test_postgres_publishes_stable_minimized_snapshot(privacy_db):
    from clinicaflow.privacy import anonymize
    from clinicaflow.storage import connect_local

    identity = Identity.from_config(SECRET, "fixture")
    other = "other-private-id"
    first = seed_run(privacy_db, identity, [SOURCE_ID, other])
    second = seed_run(privacy_db, identity, [other, SOURCE_ID])
    snapshot = anonymize(privacy_db, first)
    assert anonymize(privacy_db, first) == snapshot
    other_snapshot = anonymize(privacy_db, second)
    assert other_snapshot != snapshot

    with connect_local(privacy_db) as conn, conn.cursor() as cursor:
        cursor.execute(
            "SELECT patient_id FROM clinicaflow_research.conditions "
            "WHERE snapshot_id IN (%s, %s)",
            (snapshot, other_snapshot),
        )
        assert cursor.fetchall() == [(identity.patient_id(SOURCE_ID),)] * 2
        cursor.execute(
            "SELECT drug_code, has_metformin FROM clinicaflow_research.medications "
            "WHERE snapshot_id = %s",
            (snapshot,),
        )
        assert cursor.fetchone() == ("860975", True)
        cursor.execute(
            "SELECT lab_code, numeric_value, unit "
            "FROM clinicaflow_research.observations "
            "WHERE snapshot_id = %s ORDER BY observation_date",
            (snapshot,),
        )
        assert cursor.fetchall() == [
            ("4548-4", Decimal("6.2"), "%"),
            ("2345-7", None, None),
            ("55555-5", None, None),
        ]
        cursor.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'clinicaflow_research'
            """
        )
        columns = {name for (name,) in cursor}
        assert columns == {
            "snapshot_id",
            "patient_id",
            "birth_date",
            "row_id",
            "diagnosis_code",
            "drug_code",
            "start_date",
            "has_metformin",
            "lab_code",
            "observation_date",
            "numeric_value",
            "unit",
            "privacy_version",
        }
        cursor.execute(
            """
            SELECT count(*) FROM pg_namespace AS namespace
            CROSS JOIN LATERAL aclexplode(namespace.nspacl) AS grant_entry
            WHERE namespace.nspname IN ('clinicaflow_private', 'clinicaflow_research')
              AND grant_entry.grantee = 0
            """
        )
        assert cursor.fetchone() == (0,)


def test_postgres_publication_requires_complete_capture(privacy_db):
    from clinicaflow.privacy import anonymize

    legacy = seed_run(privacy_db, None, [SOURCE_ID])
    with pytest.raises(ConfigurationError, match="Re-ingest"):
        anonymize(privacy_db, legacy)
    identity = Identity.from_config(SECRET, "fixture")
    incomplete = seed_run(privacy_db, identity, [SOURCE_ID], missing_mapping=True)
    with pytest.raises(ConfigurationError, match="complete patient identity mapping"):
        anonymize(privacy_db, incomplete)
