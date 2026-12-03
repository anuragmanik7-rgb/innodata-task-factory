"""Pinned constants shared by every stage (pinned for repeatability)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = Path(__file__).resolve().parent / "templates"

# Every generated task runs with the chosen repo's own language and test runner
# (click: Python + pytest). These pins go into every generated Dockerfile.
PYTHON_IMAGE = "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
PYTEST_VERSION = "8.4.1"
# pytest and its own dependencies, pinned to the versions the validated tasks ran with.
PYTEST_PINS = ("pytest==8.4.1", "iniconfig==2.3.1", "packaging==26.4", "pluggy==1.7.0", "Pygments==2.21.0")
# Who the generated task.toml names as author: the generator, not a person.
TASK_AUTHOR = os.environ.get("TFACTORY_AUTHOR", "tfactory (automated task generation)")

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
