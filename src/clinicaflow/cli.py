import argparse
import logging
import os
from collections.abc import Sequence
from uuid import UUID

from clinicaflow.config import LOG_LEVELS, ConfigurationError, Settings
from clinicaflow.identity import Identity


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse errors can contain caller-supplied paths and values.
        super().error("Invalid command line. Run clinicaflow --help for usage.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = ArgumentParser(
        prog="clinicaflow",
        description="Prepare ClinicaFlow data and run the research cohort.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("CLINICAFLOW_DATA_DIR"),
        help="folder containing the four CSVs (or set CLINICAFLOW_DATA_DIR)",
    )
    parser.add_argument(
        "--log-level",
        default=os.environ.get("CLINICAFLOW_LOG_LEVEL", "INFO"),
        help="DEBUG, INFO, WARNING, or ERROR (or set CLINICAFLOW_LOG_LEVEL)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--ingest",
        action="store_true",
        help="load the CSVs into local PostgreSQL using CLINICAFLOW_DSN",
    )
    mode.add_argument(
        "--normalize",
        metavar="RUN_ID",
        help="normalize a completed local PostgreSQL ingestion run",
    )
    mode.add_argument(
        "--anonymize",
        metavar="RUN_ID",
        help="publish a protected snapshot from a completed normalization run",
    )
    mode.add_argument(
        "--cohort",
        metavar="SNAPSHOT_ID",
        help="run the metformin and HbA1c cohort against a protected snapshot",
    )
    args = parser.parse_args(argv)

    logger = logging.Logger("clinicaflow", level=logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.addHandler(handler)

    if any(mode is not None for mode in (args.normalize, args.anonymize, args.cohort)):
        level = args.log_level.upper()
        if level not in LOG_LEVELS:
            logger.error("Log level must be DEBUG, INFO, WARNING, or ERROR.")
            return 2
        logger.setLevel(level)
        if args.cohort is not None:
            return _cohort(args.cohort, logger)
        if args.anonymize is not None:
            return _anonymize(args.anonymize, logger)
        return _normalize(args.normalize, logger)

    try:
        settings = Settings.from_values(args.data_dir, args.log_level)
        logger.setLevel(settings.log_level)
        missing = settings.missing_files()
    except ConfigurationError as error:
        logger.error("%s", error)
        return 2
    except OSError:
        logger.error("Unable to check the data directory.")
        return 2

    if missing:
        logger.error("Missing required files: %s", ", ".join(missing))
        return 2

    if args.ingest:
        return _ingest(settings, logger)

    logger.info("Input folder check passed. All four required CSV files are present.")
    return 0


def _ingest(settings: Settings, logger: logging.Logger) -> int:
    dsn = os.environ.get("CLINICAFLOW_DSN", "")
    if not dsn.strip():
        logger.error("Set CLINICAFLOW_DSN to connect to local PostgreSQL.")
        return 2

    try:
        from clinicaflow.sources import InputFileError
        from clinicaflow.storage import StorageError, ingest
    except ImportError:
        logger.error("Install ingestion dependencies with uv sync --group ingestion.")
        return 2

    try:
        identity = Identity.from_config(
            os.environ.get("CLINICAFLOW_IDENTITY_KEY"),
            os.environ.get("CLINICAFLOW_IDENTITY_SCOPE"),
        )
        run_id, counts = ingest(settings.data_dir, dsn, identity=identity)
    except (ConfigurationError, InputFileError, StorageError) as error:
        logger.error("%s", error)
        return 2
    except Exception:
        # Unexpected library errors can carry input values or database details.
        logger.error("Ingestion stopped unexpectedly. No partial load was published.")
        return 2

    for file in counts:
        logger.info(
            "%s: %d seen, %d loaded, %d rejected",
            file.filename,
            file.seen,
            file.loaded,
            file.rejected,
        )
    logger.info("Ingestion complete. Run ID: %s", run_id)
    return 0


def _normalize(raw_run_id: str, logger: logging.Logger) -> int:
    try:
        run_id = UUID(raw_run_id)
    except ValueError:
        logger.error("--normalize requires a valid ingestion run ID.")
        return 2
    dsn = os.environ.get("CLINICAFLOW_DSN", "")
    if not dsn.strip():
        logger.error("Set CLINICAFLOW_DSN to connect to local PostgreSQL.")
        return 2
    try:
        from clinicaflow.normalization import normalize
        from clinicaflow.storage import StorageError
    except ImportError:
        logger.error("Install ingestion dependencies with uv sync --group ingestion.")
        return 2

    try:
        normalization_id, counts, effects = normalize(dsn, run_id)
    except (ConfigurationError, StorageError) as error:
        logger.error("%s", error)
        return 2
    except Exception:
        logger.error(
            "Normalization stopped unexpectedly. No partial result was published."
        )
        return 2
    for filename, seen, kept, excluded in counts:
        logger.info("%s: %d seen, %d kept, %d excluded", filename, seen, kept, excluded)
    for filename, rule, affected in effects:
        logger.info("%s: %s affected %d rows", filename, rule, affected)
    logger.info("Normalization complete. Run ID: %s", normalization_id)
    return 0


def _anonymize(raw_run_id: str, logger: logging.Logger) -> int:
    try:
        run_id = UUID(raw_run_id)
    except ValueError:
        logger.error("--anonymize requires a valid normalization run ID.")
        return 2
    dsn = os.environ.get("CLINICAFLOW_DSN", "")
    if not dsn.strip():
        logger.error("Set CLINICAFLOW_DSN to connect to local PostgreSQL.")
        return 2
    try:
        from clinicaflow.privacy import anonymize
        from clinicaflow.storage import StorageError
    except ImportError:
        logger.error("Install ingestion dependencies with uv sync --group ingestion.")
        return 2

    try:
        snapshot_id = anonymize(dsn, run_id)
    except (ConfigurationError, StorageError) as error:
        logger.error("%s", error)
        return 2
    except Exception:
        logger.error(
            "Publication stopped unexpectedly. No partial result was published."
        )
        return 2
    logger.info("Protected snapshot complete. Snapshot ID: %s", snapshot_id)
    return 0


def _cohort(raw_snapshot_id: str, logger: logging.Logger) -> int:
    try:
        snapshot_id = UUID(raw_snapshot_id)
    except ValueError:
        logger.error("--cohort requires a valid protected snapshot ID.")
        return 2
    dsn = os.environ.get("CLINICAFLOW_DSN", "")
    if not dsn.strip():
        logger.error("Set CLINICAFLOW_DSN to connect to local PostgreSQL.")
        return 2
    try:
        from clinicaflow.cohort import RESEARCH_QUESTION, run_cohort
        from clinicaflow.storage import StorageError
    except ImportError:
        logger.error("Install ingestion dependencies with uv sync --group ingestion.")
        return 2

    try:
        counts = run_cohort(dsn, snapshot_id)
    except (ConfigurationError, StorageError) as error:
        logger.error("%s", error)
        return 2

    print(RESEARCH_QUESTION)
    for stage, value in counts.report():
        print(f"{stage}: {value}")
    return 0
