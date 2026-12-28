import json
import sys
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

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
    assert {"/", "/counts/diagnosis", "/counts/drug", "/counts/lab"}.issubset(paths)

    root_route = next(r for r in vercel_entry.app.routes if r.path == "/")
    assert root_route.endpoint() == {
        "service": "ClinicalLens Aggregate API",
        "message": "Backend is live!",
        "status": "ok",
        "minimum_count": 10,
        "endpoints": ["/counts/diagnosis", "/counts/drug", "/counts/lab"],
        "docs": "/docs",
    }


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


def test_bundled_demo_artifacts_are_aggregate_only():
    demo_dir = Path(__file__).resolve().parent.parent / "frontend" / "demo"
    assert not (demo_dir / "protected.json").exists()
    assert not (demo_dir / "verification-clean.json").exists()
    assert not (demo_dir / "verification-malformed.json").exists()

    report = json.loads((demo_dir / "dashboard.json").read_text(encoding="utf-8"))
    assert report["version"] == 1
    assert report["cohort"][0]["count"] == 3539
    assert report["cohort"][-1]["count"] == 66
    assert report["date_shift"]["cohort_matches"] is True
    assert report["date_shift"]["before"] == report["date_shift"]["after"] == 66
