from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

DATA_FILES = ("patients.csv", "conditions.csv", "medications.csv", "observations.csv")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigurationError(ValueError):
    """A configuration problem whose message is safe to show."""


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path = field(repr=False)
    log_level: str

    @classmethod
    def from_values(cls, data_dir: str | None, log_level: str) -> Self:
        if not data_dir or not data_dir.strip():
            raise ConfigurationError("Set --data-dir or CLINICAFLOW_DATA_DIR.")
        level = log_level.upper()
        if level not in LOG_LEVELS:
            raise ConfigurationError(
                "Log level must be DEBUG, INFO, WARNING, or ERROR."
            )
        return cls(data_dir=Path(data_dir), log_level=level)

    def missing_files(self) -> tuple[str, ...]:
        if not self.data_dir.is_dir():
            raise ConfigurationError("Data directory is missing or is not a directory.")
        return tuple(
            name for name in DATA_FILES if not (self.data_dir / name).is_file()
        )
