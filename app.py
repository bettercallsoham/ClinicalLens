"""Vercel entrypoint for the synthetic aggregate API."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from clinicaflow.api import app  # noqa: E402

__all__ = ["app"]
