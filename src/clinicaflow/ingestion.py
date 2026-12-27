import hashlib
import secrets

import polars as pl

from clinicaflow.sources import Batch, Source


class BatchValidator:
    def __init__(self) -> None:
        # Source patient IDs live in memory only. Record ordinals identify patients
        # inside this run, with persistent pseudonyms scheduled for Phase 4.
        self.patient_keys: dict[str, int] = {}
        self.handle_key = secrets.token_bytes(32)

    def validate(self, source: Source, batch: Batch) -> Batch:
        if not batch.rows:
            return batch

        frame = pl.DataFrame(
            batch.rows,
            schema={
                "source_record": pl.Int64,
                "patient": pl.String,
                **dict.fromkeys(source.fields, pl.String),
            },
            orient="row",
        )
        missing_patient = pl.col("patient").str.strip_chars().eq("")
        reason = pl.when(missing_patient).then(pl.lit("missing_patient_key"))
        if source.name != "patients":
            patient_key = pl.lit(None, dtype=pl.Int64)
            if self.patient_keys:
                patient_key = pl.col("patient").replace_strict(
                    self.patient_keys, default=None, return_dtype=pl.Int64
                )
            frame = frame.with_columns(patient_key.alias("patient_key"))
            reason = (
                reason.when(pl.col("CODE").str.strip_chars().eq(""))
                .then(pl.lit("missing_code"))
                .when(pl.col("patient_key").is_null())
                .then(pl.lit("unknown_patient"))
            )
        frame = frame.with_columns(reason.otherwise(None).alias("rejection"))
        rejected = batch.rejected
        rejected.extend(
            frame.filter(pl.col("rejection").is_not_null())
            .select("source_record", "rejection")
            .iter_rows()
        )
        accepted = frame.filter(pl.col("rejection").is_null())

        if source.name == "patients":
            return self._patients(accepted, source, rejected)

        for field in ("ENCOUNTER", "PAYER"):
            if field in source.fields:
                accepted = accepted.with_columns(
                    pl.col(field).map_elements(
                        lambda value, kind=field: self._opaque_handle(kind, value),
                        return_dtype=pl.String,
                    )
                )
        return Batch(
            accepted.select("source_record", "patient_key", *source.fields).rows(),
            rejected,
        )

    def _patients(
        self, frame: pl.DataFrame, source: Source, rejected: list[tuple[int, str]]
    ) -> Batch:
        accepted = []
        for record, patient, *fields in frame.select(
            "source_record", "patient", *source.fields
        ).iter_rows():
            if patient in self.patient_keys:
                rejected.append((record, "duplicate_patient_key"))
                continue
            self.patient_keys[patient] = record
            accepted.append((record, record, *fields))
        return Batch(accepted, rejected)

    def _opaque_handle(self, field: str, value: str) -> str | None:
        if not value.strip():
            return None
        return hashlib.blake2b(
            value.encode(), key=self.handle_key, person=field.encode(), digest_size=16
        ).hexdigest()
