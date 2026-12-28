"""Aggregate-only PostgreSQL access for a configured protected snapshot."""

import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Self
from uuid import UUID

import psycopg
from psycopg import sql

from clinicaflow.cohort import MIN_REPORT_COUNT
from clinicaflow.config import ConfigurationError
from clinicaflow.storage import StorageError, connect_local

COMPARISONS = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<=", "eq": "="}


@dataclass(frozen=True, slots=True)
class QueryStore:
    dsn: str = field(repr=False)
    snapshot_id: UUID

    @classmethod
    def from_environment(cls) -> Self:
        dsn = os.environ.get("CLINICAFLOW_API_DSN", "")
        if not dsn.strip():
            raise ConfigurationError(
                "Set CLINICAFLOW_API_DSN for the read-only API role."
            )
        try:
            configured = os.environ.get("CLINICAFLOW_SNAPSHOT_ID", "").strip()
            if not configured:
                configured = (
                    Path("artifacts/snapshot.id").read_text(encoding="ascii").strip()
                )
            snapshot_id = UUID(configured)
        except (OSError, UnicodeError, ValueError):
            raise ConfigurationError(
                "Set CLINICAFLOW_SNAPSHOT_ID to a protected snapshot."
            ) from None
        return cls(dsn, snapshot_id)

    def diagnosis(self, code: str) -> int | None:
        return self._count("conditions", sql.SQL("diagnosis_code = %s"), (code,))

    def drug(self, drug: str) -> int | None:
        if drug == "metformin":
            return self._count("medications", sql.SQL("has_metformin"), ())
        return self._count("medications", sql.SQL("drug_code = %s"), (drug,))

    def lab(self, code: str, unit: str, comparison: str, value: Decimal) -> int | None:
        operator = sql.SQL(COMPARISONS[comparison])
        predicate = sql.SQL(
            "lab_code = %s AND unit = %s AND numeric_value {} %s"
        ).format(operator)
        return self._count("observations", predicate, (code, unit, value))

    def _count(self, table: str, predicate: sql.Composable, args: tuple) -> int | None:
        query = sql.SQL(
            """
            SELECT CASE WHEN matches.total >= %s THEN matches.total END
            FROM (
                SELECT count(DISTINCT patient_id) AS total
                FROM {table}
                WHERE snapshot_id = %s AND {predicate}
            ) AS matches
            """
        ).format(
            table=sql.Identifier("clinicaflow_research", table), predicate=predicate
        )
        try:
            with (
                self._connect() as conn,
                conn.transaction(),
                conn.cursor() as cursor,
            ):
                cursor.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                )
                cursor.execute("SET LOCAL statement_timeout = '10s'")
                row = cursor.execute(
                    "SELECT 1 FROM clinicaflow_research.snapshots "
                    "WHERE snapshot_id = %s",
                    (self.snapshot_id,),
                ).fetchone()
                if row is None:
                    raise StorageError("The configured snapshot is unavailable.")
                result = cursor.execute(
                    query, (MIN_REPORT_COUNT, self.snapshot_id, *args)
                ).fetchone()
                return result[0]
        except (psycopg.Error, ConfigurationError):
            raise StorageError("The configured snapshot is unavailable.") from None

    def _connect(self) -> psycopg.Connection:
        if os.environ.get("CLINICAFLOW_HOSTED_DEMO") != "1":
            return connect_local(self.dsn)
        from psycopg.conninfo import conninfo_to_dict

        options = conninfo_to_dict(self.dsn)
        sslmode = options.get("sslmode")
        if not options.get("host") or sslmode in {
            "disable",
            "allow",
            "prefer",
        }:
            raise ConfigurationError(
                "Hosted demo requires a TLS PostgreSQL connection."
            )
        connect_kwargs: dict[str, object] = {
            "autocommit": True,
            "connect_timeout": 5,
            "prepare_threshold": None,
        }
        if not sslmode:
            connect_kwargs["sslmode"] = "require"
        return psycopg.connect(self.dsn, **connect_kwargs)
