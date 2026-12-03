"""Pinned constants shared by every stage (pinned for repeatability)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = Path(__file__).resolve().parent / "templates"

# Every generated task runs with the chosen repo's own language and test runner
# (click: Python + pytest). These pins go into every generated Dockerfile.
PYTHON_IMAGE = "python:3.12-slim"
PYTEST_VERSION = "8.4.1"

# Repeat counts for test-id derivation (stability across runs).
STABILITY_RUNS = 3

# Models used by the LLM stages (declared in docs/TECHNICAL.md).
DEFAULT_MODEL = os.environ.get("TFACTORY_MODEL", "claude-sonnet-5-5")


def load_dotenv() -> None:
    """Populate os.environ from a gitignored .env file, never overriding real env vars."""
    path = ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
