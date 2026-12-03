"""Render the static Harbor task files from templates."""

from __future__ import annotations

import json
from pathlib import Path

from . import config


def fill(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace(f"@@{key}@@", value)
    return text


def toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)  # JSON string syntax is valid TOML basic string


def template(name: str) -> str:
    return (config.TEMPLATES / name).read_text(encoding="utf-8")


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def render_image_files(dest_env: Path, dest_tests: Path, state: dict) -> None:
    """Write environment/Dockerfile and tests/Dockerfile for the recorded commit."""
    values = {
        "PYTHON_IMAGE": config.PYTHON_IMAGE,
        "PYTEST_VERSION": config.PYTEST_VERSION,
        "PIP_PINS": " ".join(config.PYTEST_PINS),
        "BASE_COMMIT": state["commit"],
        "REPO_URL": state["repo_url"],
        "TAG": state.get("tag") or state["commit"][:12],
    }
    dockerfile = fill(template("Dockerfile.env"), values)
    write(dest_env / "Dockerfile", dockerfile)
    write(dest_tests / "Dockerfile", dockerfile + "\nCOPY . /tests/\n")
