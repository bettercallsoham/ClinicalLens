import json
import sys
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest

from clinicaflow.config import ConfigurationError
from clinicaflow.query_api_store import QueryStore


def test_vercel_entrypoint_exports_fastapi_app():
    root = str(Path(__file__).resolve().parent.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    import app as vercel_entry

    assert vercel_entry.app.title == "ClinicalLens Aggregate API"
    paths = {route.path for route in vercel_entry.app.routes}
    assert {"/counts/diagnosis", "/counts/drug", "/counts/lab"}.issubset(paths)


def test_hosted_demo_connect_requires_tls_and_preserves_verify_full(monkeypatch):
    monkeypatch.setenv("CLINICAFLOW_HOSTED_DEMO", "1")
    insecure = QueryStore(
        "postgresql://user:pw@db.example/app?sslmode=disable", uuid4()
    )
    with pytest.raises(ConfigurationError, match="TLS"):
        insecure._connect()

    no_host = QueryStore("dbname=app sslmode=require", uuid4())
    with pytest.raises(ConfigurationError, match="TLS"):
        no_host._connect()

    strict = QueryStore(
        "postgresql://user:pw@db.example/app?sslmode=verify-full", uuid4()
    )
    with patch("clinicaflow.query_api_store.psycopg.connect") as connect:
        strict._connect()
        connect.assert_called_once_with(
            strict.dsn, autocommit=True, connect_timeout=5, prepare_threshold=None
        )

    unspecified = QueryStore("postgresql://user:pw@db.example/app", uuid4())
    with patch("clinicaflow.query_api_store.psycopg.connect") as connect:
        unspecified._connect()
        connect.assert_called_once_with(
            unspecified.dsn,
            autocommit=True,
            connect_timeout=5,
            prepare_threshold=None,
            sslmode="require",
        )


def test_local_mode_still_refuses_remote_host(monkeypatch):
    monkeypatch.delenv("CLINICAFLOW_HOSTED_DEMO", raising=False)
    remote = QueryStore("postgresql://user:pw@db.example/app?sslmode=require", uuid4())
    with pytest.raises(ConfigurationError, match="local PostgreSQL"):
        remote._connect()


def test_hosted_demo_disables_localhost_trusted_host_middleware(monkeypatch):
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from clinicaflow.api import create_app

    monkeypatch.delenv("CLINICAFLOW_HOSTED_DEMO", raising=False)
    local_app = create_app()
    assert any(m.cls is TrustedHostMiddleware for m in local_app.user_middleware)

    monkeypatch.setenv("CLINICAFLOW_HOSTED_DEMO", "1")
    hosted_app = create_app()
    assert not any(m.cls is TrustedHostMiddleware for m in hosted_app.user_middleware)


def test_bundled_demo_artifacts_are_synthetic_and_valid():
    demo_dir = Path(__file__).resolve().parent.parent / "frontend" / "demo"
    protected = json.loads((demo_dir / "protected.json").read_text(encoding="utf-8"))
    assert protected["source"] == "synthetic"
    UUID(protected["snapshot_id"])
    assert len(protected["rows"]["patients"]) == 12
    assert len(protected["rows"]["snapshots"]) == 1

    for name in (
        "dashboard.json",
        "verification-clean.json",
        "verification-malformed.json",
    ):
        report = json.loads((demo_dir / name).read_text(encoding="utf-8"))
        assert report["version"] == 1
        assert report["cohort"][-1]["count"] == 10
        assert "fixture-private-identifier" not in json.dumps(report)
        assert protected["snapshot_id"] not in json.dumps(report)
