import argparse
import logging
import os
from collections.abc import Sequence

from clinicaflow.config import ConfigurationError, Settings


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse errors can contain caller-supplied paths and values.
        super().error("Invalid command line. Run clinicaflow --help for usage.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = ArgumentParser(
        prog="clinicaflow",
        description="Check an input folder or ingest it into local PostgreSQL.",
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
    parser.add_argument(
        "--ingest",
        action="store_true",
        help="load the CSVs into local PostgreSQL using CLINICAFLOW_DSN",
    )
    args = parser.parse_args(argv)

    logger = logging.Logger("clinicaflow", level=logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.addHandler(handler)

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
        run_id, counts = ingest(settings.data_dir, dsn)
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
