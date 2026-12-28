from collections import Counter
from importlib.resources import files
from itertools import batched
from uuid import UUID, uuid4

import psycopg
from psycopg import sql

from clinicaflow.config import ConfigurationError
from clinicaflow.quality import RULE_VERSION, Rules, generic_drug
from clinicaflow.sources import SOURCES, Source
from clinicaflow.storage import StorageError, _copy, connect_local

FIELDS = {
    "patients": ("birth_date", "death_date"),
    "conditions": ("start_date", "stop_date", "encounter_key", "code", "description"),
    "medications": (
        "start_date",
        "stop_date",
        "payer_key",
        "encounter_key",
        "code",
        "generic_ingredients",
        "base_cost",
        "payer_coverage",
        "dispenses",
        "total_cost",
        "reason_code",
        "reason_description",
    ),
    "observations": (
        "observation_date",
        "encounter_key",
        "code",
        "description",
        "numeric_value",
        "text_value",
        "unit",
    ),
}


def normalize_row(
    source: str, raw: tuple, inferred_units: dict[str, str]
) -> tuple[tuple, list[tuple[str, str]]]:
    rules = Rules()
    if source == "patients":
        birth = rules.day("birth_date", raw[0])
        row = birth, rules.end_day("death_date", raw[1], birth)
    elif source == "conditions":
        start = rules.day("start_date", raw[0])
        row = (
            start,
            rules.end_day("stop_date", raw[1], start),
            raw[2],
            rules.text("code", raw[3]),
            rules.text("description", raw[4]),
        )
    elif source == "medications":
        start = rules.day("start_date", raw[0])
        ingredients = generic_drug(rules.text("drug", raw[5]))
        rules.changes.append(
            ("drug", "generic_drug" if ingredients else "unresolved_drug")
        )
        row = (
            start,
            rules.end_day("stop_date", raw[1], start),
            raw[2],
            raw[3],
            rules.text("code", raw[4]),
            list(ingredients) if ingredients else None,
            rules.number("base_cost", raw[6]),
            rules.number("payer_coverage", raw[7]),
            rules.dispenses(raw[8]),
            rules.number("total_cost", raw[9]),
            rules.text("reason_code", raw[10]),
            rules.text("reason_description", raw[11]),
        )
    else:
        code = rules.text("code", raw[2])
        kind = (rules.text("type", raw[6]) or "").lower()
        numeric, unit, text = rules.lab(
            code, kind, raw[4], raw[5], inferred_units.get(code) if code else None
        )
        row = (
            rules.day("observation_date", raw[0]),
            raw[1],
            code,
            rules.text("description", raw[3]),
            numeric,
            text,
            unit,
        )
    return row, rules.changes


def normalize(
    dsn: str, ingestion_run_id: UUID
) -> tuple[UUID, list[tuple], list[tuple]]:
    try:
        with connect_local(dsn) as conn:
            with conn.transaction(), conn.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(1936289127)")
                cursor.execute(
                    files("clinicaflow")
                    .joinpath("normalization.sql")
                    .read_text("utf-8")
                )
            with conn.transaction(), conn.cursor() as cursor:
                cursor.execute(
                    "SELECT 1 FROM clinicaflow.ingestion_runs "
                    "WHERE run_id = %s AND status = 'completed' FOR UPDATE",
                    (ingestion_run_id,),
                )
                if cursor.fetchone() is None:
                    raise ConfigurationError(
                        "The ingestion run does not exist or did not complete."
                    )
                cursor.execute(
                    "SELECT normalization_id FROM clinicaflow.normalization_runs "
                    "WHERE ingestion_run_id = %s AND rule_version = %s",
                    (ingestion_run_id, RULE_VERSION),
                )
                existing = cursor.fetchone()
                if existing:
                    normalization_id = existing[0]
                else:
                    normalization_id = uuid4()
                    _write_run(conn, cursor, ingestion_run_id, normalization_id)
                counts = cursor.execute(
                    "SELECT source_file, rows_seen, rows_kept, rows_excluded "
                    "FROM clinicaflow.normalization_files WHERE normalization_id = %s "
                    "ORDER BY source_file",
                    (normalization_id,),
                ).fetchall()
                effects = cursor.execute(
                    "SELECT source_file, rule, rows_affected "
                    "FROM clinicaflow.normalization_rule_counts "
                    "WHERE normalization_id = %s "
                    "ORDER BY source_file, rule",
                    (normalization_id,),
                ).fetchall()
    except psycopg.Error:
        raise StorageError(
            "PostgreSQL normalization failed. Check the local database."
        ) from None
    return normalization_id, counts, effects


def _write_run(conn, cursor, ingestion_run_id: UUID, normalization_id: UUID) -> None:
    cursor.execute(
        "INSERT INTO clinicaflow.normalization_runs "
        "(normalization_id, ingestion_run_id, rule_version) VALUES (%s, %s, %s)",
        (normalization_id, ingestion_run_id, RULE_VERSION),
    )
    cursor.execute(
        """
        SELECT btrim(code_raw), min(btrim(units_raw))
        FROM clinicaflow.observations
        WHERE run_id = %s AND lower(btrim(type_raw)) = 'numeric'
          AND btrim(units_raw) <> ''
        GROUP BY btrim(code_raw)
        HAVING count(DISTINCT btrim(units_raw)) = 1
        """,
        (ingestion_run_id,),
    )
    inferred_units = dict(cursor.fetchall())
    for source in SOURCES:
        tallies = Counter()
        with conn.cursor(f"normalize_{source.name}") as reader:
            reader.execute(_source_query(source), (ingestion_run_id,))
            for batch in batched(reader, 5_000, strict=False):
                _write_batch(
                    cursor, source, batch, normalization_id, inferred_units, tallies
                )
        cursor.execute(
            "INSERT INTO clinicaflow.normalization_files "
            "(normalization_id, source_file, rows_seen, rows_kept, rows_excluded) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                normalization_id,
                source.filename,
                tallies.total(),
                tallies["kept"],
                tallies["excluded"],
            ),
        )
    cursor.execute(
        "UPDATE clinicaflow.normalization_runs SET finished_at = clock_timestamp() "
        "WHERE normalization_id = %s",
        (normalization_id,),
    )


def _source_query(source: Source) -> sql.Composed:
    columns = sql.SQL(", ").join(
        sql.Identifier("raw", name) for name in ("patient_key", *source.data_columns)
    )
    return sql.SQL(
        """
        SELECT raw.source_record, {columns},
               row_number() OVER (
                   PARTITION BY {columns} ORDER BY raw.source_record
               ) > 1,
               patient.patient_key IS NOT NULL
        FROM {table} AS raw
        LEFT JOIN clinicaflow.patients AS patient
          ON patient.run_id = raw.run_id AND patient.patient_key = raw.patient_key
        WHERE raw.run_id = %s
        """
    ).format(columns=columns, table=sql.Identifier("clinicaflow", source.name))


def _write_batch(
    cursor, source, batch, normalization_id, inferred_units, tallies
) -> None:
    kept, audit = [], []
    for record, patient, *fields, duplicate, known_patient in batch:
        if not known_patient:
            changes = [("row", "unknown_patient")]
            tallies["excluded"] += 1
        elif duplicate:
            changes = [("row", "exact_duplicate")]
            tallies["excluded"] += 1
        else:
            payload, changes = normalize_row(source.name, tuple(fields), inferred_units)
            kept.append((normalization_id, record, patient, *payload))
            tallies["kept"] += 1
        audit.extend(
            (normalization_id, source.filename, record, field, rule)
            for field, rule in changes
        )
    if kept:
        _copy(
            cursor,
            f"normalized_{source.name}",
            ("normalization_id", "source_record", "patient_key", *FIELDS[source.name]),
            kept,
        )
    if audit:
        _copy(
            cursor,
            "normalization_audit",
            ("normalization_id", "source_file", "source_record", "field", "rule"),
            audit,
        )
