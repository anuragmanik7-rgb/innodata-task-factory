"""Prompts are built only from stable inputs, and nothing in the pipeline is tied to one repository or version."""

import ast
import re
import sys
from pathlib import Path

import pytest

from tfactory import config
from tfactory.repo import RepoView, project_facts
from tfactory.stages import synthesize

ROOT = config.ROOT
CLICK = ROOT.parent / "click-src"
COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def test_pytest_output_is_normalised():
    a = ("E   AssertionError: <click.core.Command object at 0x7f3a2b1c9d50>\n"
         "tmp = /tmp/pytest-of-root/pytest-3/test_x0/file.txt\n"
         "========== 2 failed, 31 passed in 1.84s ==========\n")
    b = ("E   AssertionError: <click.core.Command object at 0x7f99aa00bb11>\n"
         "tmp = /tmp/pytest-of-root/pytest-7/test_x0/file.txt\n"
         "========== 2 failed, 31 passed in 0.52s ==========\n")
    assert synthesize.normalise_output(a) == synthesize.normalise_output(b)
    assert "2 failed, 31 passed" in synthesize.normalise_output(a)


def test_no_repository_specific_constants_in_the_pipeline():
    """Prompts and stage code must not name the starter project, its version or a generated task."""
    task_ids = [p.name for p in (ROOT / "tasks").glob("*/*") if p.is_dir()]
    allowed = {"config.py"}  # pins of the task images (python, pytest) live here
    offenders = []
    for path in sorted((ROOT / "tfactory").rglob("*")):
        if path.suffix not in (".py", ".md") or path.name in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        for needle in ["click", "8.5.1", "8.6.0", "cf19179", *task_ids]:
            for line in text.splitlines():
                if needle in line and not line.lstrip().startswith("#"):
                    offenders.append(f"{path.relative_to(ROOT)}: {needle}: {line.strip()[:80]}")
    assert offenders == []


@pytest.mark.skipif(not (CLICK / ".git").exists(), reason="needs the click clone next to the repository")
def test_project_facts_are_read_from_the_repository():
    view = RepoView(CLICK, COMMIT)
    facts = project_facts(view, {"commit": COMMIT, "tag": "8.5.1", "repo_web": "https://github.com/pallets/click"})
    assert facts["PACKAGE"] == "click"
    assert facts["PACKAGE_INIT"] == "src/click/__init__.py"
    assert facts["CHANGELOG"] == "CHANGES.md"
    assert facts["CHANGELOG_HEAD"] == "## Version 8.5.1"
    assert facts["NEXT_VERSION"] == "8.6.0"
    path, text = view.style_example(["src/click/termui.py"])
    assert path == "tests/test_termui.py" and "def test" in text


def test_mutation_operators():
    sys.path.insert(0, str(config.TEMPLATES))
    try:
        import mutate_runner as m
    finally:
        sys.path.pop(0)
    src = (
        'def f(a: "int", b=1):\n'
        '    """doc"""\n'
        '    x = 3\n'
        '    if a < b and not a:\n'
        '        print("hi", a, file=None)\n'
        '        return a + 1\n'
        '    raise ValueError(f"bad {a:>4}")\n'
    )
    tree = ast.parse(src)
    lines = set(range(1, 10))
    ops = sorted({kind for kind, _, _ in m.sites(tree, lines)})
    assert ops == sorted(["+/-", "and/or", "boundary", "compare", "delete stmt", "drop arg", "drop keyword", "drop not",
                          "int +1", "int -1", "negate if", "return None", "string"])
    strings = [n.value for kind, n, _ in m.sites(tree, lines) if kind == "string"]
    assert "doc" not in strings and "int" not in strings and ">4" not in strings  # docstring, annotation, format spec
    for i in range(len(m.sites(tree, lines))):
        mutated, kind, line, text = m.mutate(tree, lines, i)
        compile(ast.unparse(mutated), "<mutant>", "exec")  # every mutant is valid Python
    assert m.spread(8)[:3] == [0, 2, 6] and sorted(m.spread(8)) == list(range(8))
