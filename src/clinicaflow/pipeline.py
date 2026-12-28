"""Run the local ClinicaFlow pipeline and export its aggregate dashboard report."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import UUID

from clinicaflow.cli import ArgumentParser
from clinicaflow.config import ConfigurationError, Settings
from clinicaflow.identity import Identity
from clinicaflow.sources import InputFileError

SNAPSHOT_FILE = Path("artifacts/snapshot.id")


def write_snapshot_id(snapshot: UUID) -> None:
    SNAPSHOT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            "w", dir=SNAPSHOT_FILE.parent, encoding="ascii", delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(f"{snapshot}\n")
        temporary.replace(SNAPSHOT_FILE)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _publish(directory: Path, dsn: str, identity: Identity, label: str) -> UUID:
    from clinicaflow.normalization import normalize
    from clinicaflow.privacy import anonymize
    from clinicaflow.storage import ingest

    ingestion, stats = ingest(directory, dsn, identity=identity)
    print(
        f"{label}: {sum(file.loaded for file in stats):,} records loaded, "
        f"{sum(file.rejected for file in stats):,} rejected.",
        flush=True,
    )
    normalized, _, _ = normalize(dsn, ingestion)
    print(f"{label}: normalization complete.", flush=True)
    snapshot = anonymize(dsn, normalized)
    print(f"{label}: protected snapshot published.", flush=True)
    return snapshot


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(prog="python -m clinicaflow.pipeline", allow_abbrev=False)
    parser.add_argument("--data-dir", default=os.environ.get("CLINICAFLOW_DATA_DIR"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/dashboard.json"))
    parser.add_argument("--junit", type=Path)
    parser.add_argument("--verify-shift", action="store_true")
    args = parser.parse_args(argv)
    try:
        settings = Settings.from_values(args.data_dir, "INFO")
        missing = settings.missing_files()
        if missing:
            raise ConfigurationError(
                "Missing required files: " + ", ".join(missing) + "."
            )
        if args.output.suffix.lower() != ".json":
            raise ConfigurationError("Choose a JSON file for the dashboard report.")
        dsn = os.environ.get("CLINICAFLOW_DSN", "")
        identity = Identity.from_config(
            os.environ.get("CLINICAFLOW_IDENTITY_KEY"),
            os.environ.get("CLINICAFLOW_IDENTITY_SCOPE"),
        )
        if not dsn.strip() or identity is None:
            raise ConfigurationError(
                "Set a local PostgreSQL DSN, identity key, and scope."
            )

        from clinicaflow.dashboard_report import build_report, write_report

        snapshot = _publish(settings.data_dir, dsn, identity, "Original")
        shifted = None
        if args.verify_shift:
            from clinicaflow.date_shift import shift_dataset

            with TemporaryDirectory(prefix="clinicaflow-shift-") as temp:
                target = Path(temp) / "shifted"
                shift_dataset(settings.data_dir, target)
                shifted = _publish(target, dsn, identity, "Shifted")
        report = build_report(dsn, snapshot, shifted=shifted, junit=args.junit)
        if shifted is not None and not report["date_shift"]["cohort_matches"]:
            raise ConfigurationError("Before-and-after cohort counts differ.")
        write_report(report, args.output)
        write_snapshot_id(snapshot)
        result = report["cohort"][-1]
        value = result["count"] if result["count"] is not None else result["status"]
        print(f"Qualifying patients: {value}")
        if shifted is not None:
            print("Date-shift cohort verification passed.")
        print(f"Dashboard report ready. Snapshot ID: {snapshot}")
        return 0
    except (ConfigurationError, InputFileError) as error:
        print(str(error))
    except ImportError:
        print("Install pipeline dependencies with uv sync --group ingestion.")
    except (OSError, RuntimeError):
        print(
            "The local pipeline could not complete. "
            "Check PostgreSQL and output permissions."
        )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
