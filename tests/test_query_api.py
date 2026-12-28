import json
import os
import socket
from decimal import Decimal
from http.client import HTTPConnection
from importlib.resources import files
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlencode
from uuid import uuid4

import pytest


@pytest.fixture(scope="module")
def query_store():
    dsn = os.getenv("CLINICAFLOW_TEST_DSN")
    if not dsn:
        pytest.skip("Set CLINICAFLOW_TEST_DSN to a disposable PostgreSQL database")
    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    from clinicaflow.query_api_store import QueryStore
    from clinicaflow.storage import connect_local

    snapshot, outside = uuid4(), uuid4()
    patients = [f"fixture-private-{index}" for index in range(11)]
    package = files("clinicaflow")
    role_name = "api_" + uuid4().hex[:12]
    role = sql.Identifier(role_name)
    # This role is scoped to the temporary test database and activated via libpq.
    with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
        privileged = cursor.execute(
            "SELECT rolcreaterole OR rolsuper FROM pg_roles "
            "WHERE rolname = current_user"
        ).fetchone()[0]
        if not privileged:
            pytest.skip("The disposable test role requires CREATEROLE")
        for name in ("schema.sql", "normalization.sql", "identity.sql", "privacy.sql"):
            cursor.execute(package.joinpath(name).read_text("utf-8"))
        cursor.executemany(
            "INSERT INTO clinicaflow_research.snapshots VALUES (%s, 'test')",
            [(snapshot,), (outside,)],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow_research.patients "
            "(snapshot_id, patient_id) VALUES (%s, %s)",
            [(snapshot, patient) for patient in patients]
            + [(outside, "outside-fixture")],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow_research.conditions "
            "(snapshot_id, patient_id, diagnosis_code) VALUES (%s, %s, %s)",
            [(snapshot, patient, "44054006") for patient in patients[:10]]
            + [(snapshot, patient, "73211009") for patient in patients[:9]]
            + [
                (snapshot, patients[0], "44054006"),
                (snapshot, patients[0], "46635009"),
                (outside, "outside-fixture", "73211009"),
            ],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow_research.medications "
            "(snapshot_id, patient_id, drug_code, has_metformin) "
            "VALUES (%s, %s, %s, %s)",
            [(snapshot, patient, "860975", True) for patient in patients[:10]]
            + [(snapshot, patients[10], "9999999", True)],
        )
        cursor.executemany(
            "INSERT INTO clinicaflow_research.observations "
            "(snapshot_id, patient_id, lab_code, numeric_value, unit) "
            "VALUES (%s, %s, %s, %s, %s)",
            [
                (snapshot, patient, "4548-4", Decimal("6.2"), "%")
                for patient in patients[:10]
            ]
            + [
                (snapshot, patients[0], "4548-4", Decimal("6.2"), "%"),
                (snapshot, patients[10], "4548-4", Decimal("5.7"), "%"),
                (snapshot, patients[10], "4548-4", Decimal("7.2"), "mg/dL"),
            ],
        )
        cursor.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(role))
        cursor.execute(
            sql.SQL("GRANT USAGE ON SCHEMA clinicaflow_research TO {}").format(role)
        )
        for table, fields in (
            ("snapshots", "snapshot_id"),
            ("conditions", "snapshot_id, patient_id, diagnosis_code"),
            ("medications", "snapshot_id, patient_id, drug_code, has_metformin"),
            ("observations", "snapshot_id, patient_id, lab_code, unit, numeric_value"),
        ):
            cursor.execute(
                sql.SQL("GRANT SELECT ({}) ON {} TO {}").format(
                    sql.SQL(fields), sql.Identifier("clinicaflow_research", table), role
                )
            )
    role_dsn = make_conninfo(dsn, options=f"-c role={role_name}")
    try:
        with connect_local(role_dsn) as conn:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("SELECT birth_date FROM clinicaflow_research.patients")
        yield QueryStore(role_dsn, snapshot)
    finally:
        with connect_local(dsn) as conn, conn.transaction(), conn.cursor() as cursor:
            cursor.execute(sql.SQL("DROP OWNED BY {}").format(role))
            cursor.execute(sql.SQL("DROP ROLE {}").format(role))


def test_store_counts_and_suppression(query_store):
    assert query_store.diagnosis("44054006") == 10
    assert query_store.diagnosis("73211009") is None
    assert query_store.diagnosis("46635009") is None
    assert query_store.diagnosis("999999") is None
    assert query_store.drug("860975") == 10
    assert query_store.drug("metformin") == 11
    assert query_store.lab("4548-4", "%", "gt", Decimal("5.7")) == 10
    assert query_store.lab("4548-4", "%", "gte", Decimal("5.7")) == 11
    assert query_store.lab("4548-4", "%", "eq", Decimal("6.2")) == 10
    assert query_store.lab("4548-4", "%", "lt", Decimal("6.2")) is None
    assert query_store.lab("4548-4", "mg/dL", "gt", Decimal("5.7")) is None


@pytest.fixture(scope="module")
def http_api(query_store):
    pytest.importorskip("fastapi")
    uvicorn = pytest.importorskip("uvicorn")
    from clinicaflow.api import create_app

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(query_store), log_level="warning", access_log=False
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 5
            while thread.is_alive() and not server.started and monotonic() < deadline:
                sleep(0.02)
            assert server.started
            yield port
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


def get(port: int, path: str, **params):
    if params:
        path += "?" + urlencode(params)
    client = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        client.request("GET", path)
        response = client.getresponse()
        return (
            response.status,
            response.getheader("Cache-Control"),
            json.loads(response.read()),
        )
    finally:
        client.close()


def test_api_only_returns_counts_and_uniform_refusals(http_api):
    assert get(http_api, "/") == (
        200,
        "no-store",
        {
            "service": "ClinicalLens Aggregate API",
            "message": "Backend is live!",
            "status": "ok",
            "minimum_count": 10,
            "endpoints": ["/counts/diagnosis", "/counts/drug", "/counts/lab"],
            "docs": "/docs",
        },
    )
    assert get(http_api, "/counts/diagnosis", code="44054006") == (
        200,
        "no-store",
        {"count": 10},
    )
    assert get(http_api, "/counts/drug", drug="metformin") == (
        200,
        "no-store",
        {"count": 11},
    )
    assert get(
        http_api, "/counts/lab", code="4548-4", unit="%", op="gt", value="5.7"
    ) == (200, "no-store", {"count": 10})
    for code in ("999999", "46635009", "73211009"):
        assert get(http_api, "/counts/diagnosis", code=code) == (
            403,
            "no-store",
            {"detail": "Count suppressed."},
        )


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/counts/diagnosis", {"code": "fixture-private-marker"}),
        (
            "/counts/diagnosis",
            {"code": "44054006", "patient_id": "fixture-private-marker"},
        ),
        ("/counts/diagnosis?code=44054006&code=73211009", {}),
        ("/counts/drug", {"drug": "fixture-private-marker"}),
        (
            "/counts/lab",
            {
                "code": "4548-4",
                "unit": "fixture-private-marker",
                "op": "gt",
                "value": 5,
            },
        ),
        (
            "/counts/lab",
            {"code": "4548-4", "unit": "%", "op": "fixture-private-marker", "value": 5},
        ),
        ("/counts/lab", {"code": "4548-4", "unit": "%", "op": "gt", "value": "NaN"}),
    ],
)
def test_api_validation_errors_never_echo_input(http_api, path, params):
    assert get(http_api, path, **params) == (
        422,
        "no-store",
        {"detail": "Invalid query parameters."},
    )


def test_missing_snapshot_error_is_sanitized(query_store):
    from clinicaflow.query_api_store import QueryStore
    from clinicaflow.storage import StorageError

    with pytest.raises(StorageError, match="configured snapshot is unavailable"):
        QueryStore(query_store.dsn, uuid4()).diagnosis("44054006")


@pytest.mark.adversarial
def test_single_patient_lab_query_is_refused_and_audited(http_api, caplog):
    with caplog.at_level("INFO", logger="clinicaflow.audit"):
        result = get(
            http_api, "/counts/lab", code="4548-4", unit="%", op="eq", value="5.7"
        )
    assert result == (403, "no-store", {"detail": "Count suppressed."})
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == "clinicaflow.audit"
    ] == ["aggregate_refused kind=lab reason=minimum_count"]
