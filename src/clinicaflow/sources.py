import csv
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

# Limit each batch by both row count and the amount of text it holds.
BATCH_ROWS = 10_000
BATCH_CHARACTERS = 4 * 1024 * 1024
INVALID_UTF8 = re.compile(r"[\udc80-\udcff]")


class InputFileError(ValueError):
    """A source failure described without any source values or local paths."""

    def __init__(self, filename: str, record: int, reason: str) -> None:
        self.filename = filename
        self.record = record
        self.reason = reason
        super().__init__(f"{filename}, record {record}: {reason}.")


@dataclass(frozen=True, slots=True)
class Source:
    name: str
    columns: tuple[str, ...]
    fields: tuple[str, ...]
    patient_key: str

    @property
    def filename(self) -> str:
        return f"{self.name}.csv"

    @property
    def data_columns(self) -> tuple[str, ...]:
        return tuple(
            f"{field.lower()}_key" if field in ("ENCOUNTER", "PAYER")
            else f"{field.lower()}_raw"
            for field in self.fields
        )


SOURCES = (
    Source(
        "patients",
        tuple(
            "Id BIRTHDATE DEATHDATE SSN DRIVERS PASSPORT PREFIX FIRST LAST SUFFIX "
            "MAIDEN MARITAL RACE ETHNICITY GENDER BIRTHPLACE ADDRESS CITY STATE "
            "COUNTY ZIP LAT LON HEALTHCARE_EXPENSES HEALTHCARE_COVERAGE".split()
        ),
        ("BIRTHDATE", "DEATHDATE"),
        "Id",
    ),
    Source(
        "conditions",
        ("START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"),
        ("START", "STOP", "ENCOUNTER", "CODE", "DESCRIPTION"),
        "PATIENT",
    ),
    Source(
        "medications",
        tuple(
            "START STOP PATIENT PAYER ENCOUNTER CODE DESCRIPTION BASE_COST "
            "PAYER_COVERAGE DISPENSES TOTALCOST REASONCODE REASONDESCRIPTION".split()
        ),
        tuple(
            "START STOP PAYER ENCOUNTER CODE DESCRIPTION BASE_COST PAYER_COVERAGE "
            "DISPENSES TOTALCOST REASONCODE REASONDESCRIPTION".split()
        ),
        "PATIENT",
    ),
    Source(
        "observations",
        ("DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"),
        ("DATE", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"),
        "PATIENT",
    ),
)


@dataclass(slots=True)
class Batch:
    rows: list[tuple]
    rejected: list[tuple[int, str]]


def read_batches(directory: Path, source: Source) -> Iterator[Batch]:
    """Stream intact CSV records and retain the ordinal of each disposition."""
    record = 1
    try:
        with (directory / source.filename).open(
            encoding="utf-8-sig", errors="surrogateescape", newline=""
        ) as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, [])
            if (
                not all(header)
                or any(INVALID_UTF8.search(name) for name in header)
                or len(header) != len(set(header))
                or not set(source.columns).issubset(header)
            ):
                raise InputFileError(source.filename, 1, "invalid_header")

            columns = (source.patient_key, *source.fields)
            projection = [header.index(col) for col in columns]
            batch = Batch([], [])
            characters = 0

            while True:
                record += 1
                row = next(reader, None)
                if row is None:
                    break
                if len(row) != len(header):
                    batch.rejected.append((record, "invalid_field_count"))
                elif any(INVALID_UTF8.search(value) for value in row):
                    batch.rejected.append((record, "invalid_utf8"))
                elif any("\x00" in value for value in row):
                    batch.rejected.append((record, "nul_character"))
                else:
                    selected = tuple(row[i] for i in projection)
                    batch.rows.append((record, *selected))
                    characters += sum(map(len, selected))
                if (
                    len(batch.rows) + len(batch.rejected) >= BATCH_ROWS
                    or characters >= BATCH_CHARACTERS
                ):
                    yield batch
                    batch = Batch([], [])
                    characters = 0
            if batch.rows or batch.rejected:
                yield batch
    except UnicodeError:
        raise InputFileError(source.filename, record, "invalid_utf8") from None
    except csv.Error:
        raise InputFileError(source.filename, record, "invalid_csv_framing") from None
    except OSError:
        raise InputFileError(source.filename, record, "input_read_failed") from None
