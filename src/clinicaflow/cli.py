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
        description="Check a folder for the four ClinicaFlow input files.",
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

    logger.info("Input folder check passed. All four required CSV files are present.")
    return 0
