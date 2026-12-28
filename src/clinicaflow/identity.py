"""Create dataset-scoped patient pseudonyms without retaining source identifiers."""

import hmac
import re
from dataclasses import dataclass, field
from typing import Self

from clinicaflow.config import ConfigurationError

IDENTITY_VERSION = "hmac-sha256-v1"
KEY_FORMAT = re.compile(r"[0-9a-fA-F]{64}")
SCOPE_FORMAT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True, slots=True)
class Identity:
    _key: bytes = field(repr=False)
    scope: str = field(repr=False)

    @classmethod
    def from_config(cls, key: str | None, scope: str | None) -> Self | None:
        if not key and not scope:
            return None
        if not key or not KEY_FORMAT.fullmatch(key):
            raise ConfigurationError(
                "CLINICAFLOW_IDENTITY_KEY must contain 64 hex characters."
            )
        if not scope or not SCOPE_FORMAT.fullmatch(scope):
            raise ConfigurationError(
                "Set CLINICAFLOW_IDENTITY_SCOPE to a stable label using letters, "
                "digits, dots, underscores, or hyphens."
            )
        return cls(bytes.fromhex(key), scope)

    def patient_id(self, source_id: str) -> str:
        domain = f"clinicaflow/patient/{IDENTITY_VERSION}/{self.scope}\0"
        digest = hmac.digest(self._key, (domain + source_id).encode("utf-8"), "sha256")
        return f"p_{digest.hex()}"
