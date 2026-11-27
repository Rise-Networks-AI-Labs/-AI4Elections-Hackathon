"""Load settings from the repo's .env file.

Values already set in the environment win, so tests and deployments can override .env.
"""
from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def load_env(path: Path = ENV_FILE) -> bool:
    """Load .env if it exists. Returns True when a file was loaded."""
    return load_dotenv(path, override=False)
