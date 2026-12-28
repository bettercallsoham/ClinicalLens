from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from clinicaflow.config import ConfigurationError
from clinicaflow.identity import IDENTITY_VERSION, Identity
from clinicaflow.sources import SOURCES, InputFileError, read_batches

if TYPE_CHECKING:
    from clinicaflow.ingestion import BatchValidator


class StorageError(RuntimeError):
    """A database error whose message omits connection and row details."""


@dataclass(slots=True)
class FileCounts:
    filename: str
    loaded: int = 0
    rejected: int = 0

    @property
    def seen(self) -> int:
        return self.loaded + self.rejected


def connect_local(dsn: str) -> psycopg.Connection:
    try:
        options = conninfo_to_dict(dsn)
    except psycopg.ProgrammingError:
        raise ConfigurationError("Invalid PostgreSQL DSN in CLINICAFLOW_DSN.") from None

    loopback = {"localhost": "127.0.0.1", "127.0.0.1": "127.0.0.1", "::1": "::1"}
    host = loopback.get(options.get("host", "localhost"))
    address = options.get("hostaddr")
    if host is None or (address and address != host) or "service" in options:
        raise ConfigurationError("CLINICAFLOW_DSN must target local PostgreSQL.")
    # An explicit numeric address prevents libpq environment defaults or DNS
    # resolution from redirecting the source data to an external host.
    options.update(host=host, hostaddr=host, connect_timeout="5")
    return psycopg.connect("", autocommit=True, **options)


def _copy(
    cursor: psycopg.Cursor,
    table: str,
    columns: tuple[str, ...],
    rows: Iterable[tuple],
    *,
    schema: str = "clinicaflow",
) -> None:
    query = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(schema, table),
        sql.SQL(", ").join(map(sql.Identifier, columns)),
    )
    with cursor.copy(query) as copy:
        for row in rows:
            copy.write_row(row)


def ingest(
    directory: Path, dsn: str, *, identity: Identity | None = None
) -> tuple[UUID, tuple[FileCounts, ...]]:
    try:
        from clinicaflow.ingestion import BatchValidator
    except ImportError:
        raise ConfigurationError(
            "Install ingestion dependencies with uv sync --group ingestion."
        ) from None

    run_id = uuid4()
    started_at = datetime.now(UTC)
    try:
        with connect_local(dsn) as conn:
            with conn.transaction(), conn.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(1936289127)")
                schema = files("clinicaflow").joinpath("schema.sql").read_text("utf-8")
                cursor.execute(schema)
                if identity is not None:
                    path = files("clinicaflow").joinpath("identity.sql")
                    cursor.execute(path.read_text("utf-8"))
            try:
                with conn.transaction(), conn.cursor() as cursor:
                    counts = _load_run(
                        cursor,
                        directory,
                        run_id,
                        started_at,
                        BatchValidator(),
                        identity,
                    )
            except InputFileError as error:
                # A framing failure stops the run. Keep its safe location and
                # reason after the transaction has rolled back.
                with conn.transaction(), conn.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO clinicaflow.ingestion_runs
                            (run_id, started_at, status, failure_file,
                             failure_record, failure_reason)
                        VALUES (%s, %s, 'failed', %s, %s, %s)
                        """,
                        (
                            run_id,
                            started_at,
                            error.filename,
                            error.record,
                            error.reason,
                        ),
                    )
                raise
    except psycopg.Error:
        raise StorageError(
            "PostgreSQL ingestion failed. Check the local connection and permissions."
        ) from None
    return run_id, counts


def _load_run(
    cursor: psycopg.Cursor,
    directory: Path,
    run_id: UUID,
    started_at: datetime,
    validator: BatchValidator,
    identity: Identity | None = None,
) -> tuple[FileCounts, ...]:
    cursor.execute(
        """
        INSERT INTO clinicaflow.ingestion_runs (run_id, started_at, status)
        VALUES (%s, %s, 'completed')
        """,
        (run_id, started_at),
    )
    counts = []
    for source in SOURCES:
        file_counts = FileCounts(source.filename)
        for batch in read_batches(directory, source):
            result = validator.validate(source, batch)
            if result.rows:
                _copy(
                    cursor,
                    source.name,
                    ("run_id", "source_record", "patient_key", *source.data_columns),
                    ((run_id, *row) for row in result.rows),
                )
            if result.rejected:
                _copy(
                    cursor,
                    "ingestion_rejections",
                    ("run_id", "source_file", "source_record", "reason"),
                    ((run_id, source.filename, *row) for row in result.rejected),
                )
            file_counts.loaded += len(result.rows)
            file_counts.rejected += len(result.rejected)
        cursor.execute(
            """
            INSERT INTO clinicaflow.ingestion_files
                (run_id, source_file, rows_seen, rows_loaded, rows_rejected)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                run_id,
                source.filename,
                file_counts.seen,
                file_counts.loaded,
                file_counts.rejected,
            ),
        )
        counts.append(file_counts)
        if source.name == "patients" and identity is not None:
            _store_identities(cursor, run_id, identity, validator.patient_keys)
    cursor.execute(
        "UPDATE clinicaflow.ingestion_runs "
        "SET finished_at = clock_timestamp() WHERE run_id = %s",
        (run_id,),
    )
    return tuple(counts)


def _store_identities(
    cursor: psycopg.Cursor,
    run_id: UUID,
    identity: Identity,
    patient_keys: Mapping[str, int],
) -> None:
    cursor.execute(
        "INSERT INTO clinicaflow_private.identity_runs (run_id, identity_version) "
        "VALUES (%s, %s)",
        (run_id, IDENTITY_VERSION),
    )
    _copy(
        cursor,
        "patient_identities",
        ("run_id", "patient_key", "patient_id"),
        (
            (run_id, ordinal, identity.patient_id(source))
            for source, ordinal in patient_keys.items()
        ),
        schema="clinicaflow_private",
    )
