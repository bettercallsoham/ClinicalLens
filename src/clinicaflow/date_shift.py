"""Shift synthetic CSV calendar dates while preserving cohort eligibility."""

import csv
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from clinicaflow.cli import ArgumentParser
from clinicaflow.config import ConfigurationError
from clinicaflow.identity import Identity
from clinicaflow.quality import parse_written_day
from clinicaflow.sources import (
    SOURCES,
    InputFileError,
    Source,
    read_source_rows,
    row_issue,
)

CYCLE_YEARS = 400
MAX_YEAR = 9999
DATE_COLUMNS = {
    "patients": ("BIRTHDATE", "DEATHDATE"),
    "conditions": ("START", "STOP"),
    "medications": ("START", "STOP"),
    "observations": ("DATE",),
}


@dataclass(frozen=True, slots=True)
class ShiftResult:
    patients: int
    shifted_cells: tuple[tuple[str, int], ...]


def _columns(source: Source, header: list[str]) -> tuple[int, tuple[int, ...]]:
    return header.index(source.patient_key), tuple(
        header.index(name) for name in DATE_COLUMNS[source.name]
    )


def _patient_year_bounds(directory: Path) -> dict[str, tuple[int, int]]:
    bounds: dict[str, tuple[int, int]] = {}
    for source in SOURCES:
        records = read_source_rows(directory, source)
        header = next(records)
        patient_col, dates = _columns(source, header)
        for row in records:
            if row_issue(row, len(header)):
                continue
            patient = row[patient_col]
            if source.name == "patients" and patient.strip():
                bounds.setdefault(patient, (MAX_YEAR, 1))
            current = bounds.get(patient)
            if current is None:
                continue
            years = [
                day.year
                for col in dates
                if (day := parse_written_day(row[col].strip())) is not None
            ]
            if years:
                lo, hi = current
                bounds[patient] = min(lo, *years), max(hi, *years)
    return bounds


def _shift_amounts(directory: Path, seed: str) -> dict[str, int]:
    amounts: dict[str, int] = {}
    for patient, (earliest, latest) in _patient_year_bounds(directory).items():
        sign = hashlib.sha256(f"{seed}\0{patient}".encode()).digest()[0] & 1
        preferred = CYCLE_YEARS if sign else -CYCLE_YEARS
        for amount in (preferred, -preferred):
            if earliest + amount >= 1 and latest + amount <= MAX_YEAR:
                amounts[patient] = amount
                break
        else:
            raise ConfigurationError(
                "A patient's dates cannot fit a nonzero 400-year shift."
            )
    return amounts


def _write_shifted(
    directory: Path, dest: Path, source: Source, amounts: dict[str, int]
) -> int:
    records = read_source_rows(directory, source)
    header = next(records)
    patient_col, dates = _columns(source, header)
    shifted = 0
    with (dest / source.filename).open(
        "x", encoding="utf-8", errors="surrogateescape", newline=""
    ) as output:
        writer = csv.writer(output)
        writer.writerow(header)
        for record, row in enumerate(records, start=2):
            if not row_issue(row, len(header)):
                amount = amounts.get(row[patient_col], 0)
                for col in dates if amount else ():
                    raw = row[col]
                    day = parse_written_day(raw.strip())
                    if day is not None:
                        year = day.year + amount
                        if not 1 <= year <= MAX_YEAR:
                            raise InputFileError(
                                source.filename, record, "shift_out_of_range"
                            )
                        offset = len(raw) - len(raw.lstrip())
                        row[col] = f"{raw[:offset]}{year:04d}{raw[offset + 4 :]}"
                        shifted += 1
            writer.writerow(row)
    return shifted


def shift_dataset(
    directory: Path, output: Path, seed: str = "clinicaflow-demo"
) -> ShiftResult:
    """Create a separate complete CSV copy without changing the source files."""
    directory, output = directory.resolve(), output.resolve()
    if (
        output.exists()
        or output.is_relative_to(directory)
        or directory.is_relative_to(output)
    ):
        raise ConfigurationError(
            "Use a new output folder separate from the input folder."
        )
    if "\0" in seed:
        raise ConfigurationError("The shift seed must be ordinary text.")
    amounts = _shift_amounts(directory, seed)
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp)
        counts = tuple(
            (source.filename, _write_shifted(directory, staging, source, amounts))
            for source in SOURCES
        )
        output.mkdir(mode=0o700)
        moved: list[Path] = []
        try:
            for source in SOURCES:
                # The output directory was reserved exclusively by this invocation.
                target = output / source.filename
                (staging / source.filename).rename(target)
                moved.append(target)
        except OSError:
            for target in moved:
                target.unlink()
            output.rmdir()
            raise
    return ShiftResult(len(amounts), counts)


def verify_shift(directory: Path, shifted: Path, dsn: str, identity: Identity):
    """Run the existing CLI stages for both inputs and compare every cohort count."""
    from clinicaflow.cohort import run_cohort
    from clinicaflow.normalization import normalize
    from clinicaflow.privacy import anonymize
    from clinicaflow.storage import ingest

    results = []
    for path in (directory, shifted):
        ingestion_id, _ = ingest(path, dsn, identity=identity)
        normalized_id, _, _ = normalize(dsn, ingestion_id)
        snapshot_id = anonymize(dsn, normalized_id)
        results.append(run_cohort(dsn, snapshot_id))
    if results[0] != results[1]:
        raise ConfigurationError("Before-and-after cohort counts differ.")
    return tuple(results)


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(prog="python -m clinicaflow.date_shift", allow_abbrev=False)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", default="clinicaflow-demo")
    parser.add_argument(
        "--verify", action="store_true", help="run the local pipeline twice"
    )
    args = parser.parse_args(argv)
    try:
        dsn = os.environ.get("CLINICAFLOW_DSN", "")
        identity = None
        if args.verify:
            identity = Identity.from_config(
                os.environ.get("CLINICAFLOW_IDENTITY_KEY"),
                os.environ.get("CLINICAFLOW_IDENTITY_SCOPE"),
            )
            if not dsn.strip() or identity is None:
                raise ConfigurationError(
                    "Verification requires a local DSN, identity key, and scope."
                )
        result = shift_dataset(args.data_dir, args.output_dir, args.seed)
        print(f"Patients assigned a shift: {result.patients}")
        for filename, cells in result.shifted_cells:
            print(f"{filename}: {cells} date values shifted")
        if identity is not None:
            before, after = verify_shift(args.data_dir, args.output_dir, dsn, identity)
            for (stage, old), (_, new) in zip(
                before.report(), after.report(), strict=True
            ):
                print(f"{stage}: before {old}, after {new}")
            print("All cohort counts match under both leap-day conventions.")
        return 0
    except (ConfigurationError, InputFileError) as error:
        print(str(error))
    except OSError:
        print("Could not read or write the date-shift dataset.")
    except ImportError:
        print("Install ingestion dependencies with uv sync --group ingestion.")
    except Exception:
        print("Could not complete date-shift verification on local PostgreSQL.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
