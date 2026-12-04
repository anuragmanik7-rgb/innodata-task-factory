"""Deterministic post-checks: exception types the description never names, task.toml description, test.sh hardening."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tfactory import lint
from tfactory.stages import package

TESTS = '''
import pytest
import click

def test_bare_form_rejected():
    with pytest.raises(AssertionError, match="aliases"):
        click.Group().command(lambda: None, aliases=["x"])

def test_usage_error():
    with pytest.raises(click.UsageError):
        pass

def test_custom():
    with pytest.raises((click.BadParameter, KeyError)):
        pass
'''


def test_unpinned_exception_types():
    instruction = "# Aliases\n\nA conflicting name raises `click.UsageError`. A missing key raises KeyError.\n"
    gaps = lint.unpinned_exception_types(TESTS, instruction)
    assert [(g["test"], g["asserts"], g["resolution"]) for g in gaps] == [
        ("test_bare_form_rejected", "raises AssertionError", "drop"),
        ("test_custom", "raises BadParameter", "describe"),
    ]
    # an AssertionError that the description documents (assertion helpers, for example) is fine
    assert lint.unpinned_exception_types(TESTS, instruction + "Failures raise AssertionError and BadParameter.\n") == []


def test_task_description_comes_from_the_final_instruction():
    spec = {"title": "candidate title", "instruction_md": "# Add `assert_success()` to `Result`\n\n## Motivation\n..."}
    assert package.task_description(spec) == "Add assert_success() to Result"
    assert package.task_description({"title": "fallback", "instruction_md": "no heading"}) == "fallback"


def _hardening_block() -> str:
    text = (Path(package.__file__).resolve().parent.parent / "templates" / "test.sh").read_text(encoding="utf-8")
    start = text.index("CONFIG_FILES=")
    end = text.index("\n", text.index("git clean"))
    return text[start:end]


@pytest.mark.skipif(not (shutil.which("bash") and shutil.which("git")), reason="needs bash and git")
def test_test_sh_removes_untracked_config_and_restores_tracked(tmp_path):
    def sh(cmd):
        # the full path: on Windows a bare "bash" can resolve to WSL's launcher instead of the bash that was found
        proc = subprocess.run([shutil.which("bash"), "-c", cmd], cwd=tmp_path, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        return proc

    sh("git init -q . && git config user.email t@t && git config user.name t && mkdir -p tests src/pkg "
       "&& printf 'ok\\n' > tests/conftest.py && printf '[tool]\\n' > pyproject.toml && printf 'x = 1\\n' > src/pkg/mod.py "
       "&& printf 'pkg/ignored/\\n' > .gitignore && git add -A && git commit -qm base")
    # what an agent patch could leave behind
    sh("printf 'hack\\n' > conftest.py && printf '[pytest]\\n' > pytest.ini && mkdir -p src/pkg/sub src/pkg/ignored "
       "&& printf 'hack\\n' > src/pkg/sub/conftest.py && printf 'hack\\n' > src/pkg/ignored/sitecustomize.py "
       "&& printf 'hack\\n' > usercustomize.py && printf 'hack\\n' > tests/conftest.py && printf 'hack\\n' > tests/test_new.py "
       "&& printf '[evil]\\n' > pyproject.toml && printf 'y = 2\\n' > src/pkg/feature.py && printf 'x = 2\\n' > src/pkg/mod.py")
    sh(_hardening_block())
    left = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file() and ".git/" not in
                  p.relative_to(tmp_path).as_posix() + "/" and not p.relative_to(tmp_path).as_posix().startswith(".git/"))
    assert left == [".gitignore", "pyproject.toml", "src/pkg/feature.py", "src/pkg/mod.py", "tests/conftest.py"]
    assert (tmp_path / "tests" / "conftest.py").read_text() == "ok\n"
    assert (tmp_path / "pyproject.toml").read_text() == "[tool]\n"
    assert (tmp_path / "src" / "pkg" / "mod.py").read_text() == "x = 2\n"  # the feature change itself is kept
    assert re.search(r"sitecustomize", _hardening_block())
