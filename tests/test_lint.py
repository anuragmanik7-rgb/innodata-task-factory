"""The static checks that keep tests behavioural and task descriptions free of implementation detail."""

from tfactory import lint

CLEAN_TEST = '''
import click
import pytest
from click.testing import CliRunner


def test_keyword_is_accepted():
    @click.command()
    @click.option("--host", help_section="Network")
    def cli(host):
        click.echo(host)

    result = CliRunner().invoke(cli, ["--host", "x"])
    assert result.exit_code == 0
    assert result.output == "x\\n"


def test_env(monkeypatch):
    monkeypatch.setenv("COLUMNS", "80")
    with pytest.raises(ValueError, match="must not be empty"):
        click.Option(["--x"], help_section="")
'''


def test_behavioural_tests_pass_the_lint():
    assert lint.implementation_pins(CLEAN_TEST, "click") == []
    assert lint.tautologies(CLEAN_TEST) == []


def test_signature_position_is_rejected():
    # the pattern a judge found in an earlier task: pinning where a keyword sits in the signature
    src = '''
import inspect
import click

def test_signature_position():
    params = list(inspect.signature(click.Option.__init__).parameters)
    assert params.index("help_section") == params.index("deprecated") + 1
'''
    reasons = " ".join(r for _, r in lint.implementation_pins(src, "click"))
    assert "inspect.signature" in reasons
    assert "signature parameters" in reasons


def test_private_access_import_hygiene_and_patched_internals_are_rejected():
    src = '''
import sys
import click
from click._compat import term_len

def test_a(monkeypatch):
    assert "fractions" not in sys.modules
    ctx = click.Context(click.Command("x"))
    assert ctx._depth == 0
    monkeypatch.setattr(click.core, "echo", lambda *a: None)
    monkeypatch.setattr("click.termui.visible_prompt_func", lambda p: "y")
    assert getattr(ctx, "_meta") == {}
    open("src/click/core.py").read()
'''
    reasons = [r for _, r in lint.implementation_pins(src, "click")]
    joined = " ".join(reasons)
    assert "private module 'click._compat'" in joined
    assert "sys.modules" in joined
    assert "private attribute '_depth'" in joined
    assert "patches click.core" in joined
    assert "patches 'click.termui.visible_prompt_func'" in joined
    assert "getattr on the private name '_meta'" in joined
    assert "src/click/core.py" in joined


def test_patching_non_library_objects_is_allowed():
    src = '''
import shutil

def test_width(monkeypatch):
    monkeypatch.setattr(shutil, "get_terminal_size", lambda *a: (80, 24))
'''
    assert lint.implementation_pins(src, "click") == []


def test_tautologies_are_found():
    src = "def test_x():\n    x = 1\n    assert x is None or x is not None\n    assert True\n    assert x == x\n"
    assert lint.tautologies(src) == [3, 4, 5]


# Sentences taken from the task descriptions the judges criticised.
SPEC_LIKE = [
    "`Option.__init__` gains `help_section: str | None = None`, placed directly after `deprecated` and before `**attrs`.",
    "Unknown names: at the start of `Command.parse_args`, before any parsing, every option's lists are validated.",
    "The short-help width limit is (`formatter.width - 6 - longest visible name`).",
    "Do not add new module-level standard library imports to `termui.py`.",
    "The number is matched with a regular expression using `re.ASCII`.",
    "The result is `int(fractions.Fraction(number) * multiplier)`.",
    "The hidden tests check that the empty string raises.",
]


def test_spec_like_sentences_are_flagged():
    for sentence in SPEC_LIKE:
        assert lint.instruction_issues(sentence), sentence


FEATURE_REQUEST = """# Group related options under their own help heading

Large commands collect many options, and a single flat `Options:` block is hard to scan.

Add a `help_section` keyword to options. Options with the same section name are listed together under a heading
of their own, after the default `Options:` block.

```python
@click.option("--host", help_section="Network options")
```

## Behaviour

- Sections appear in the order their names are first used; options keep their declaration order inside a section.
- An empty section name raises `ValueError("help_section must not be empty.")`.

## Compatibility

Commands that do not use the keyword print exactly the same help as before, and existing tests must keep passing.
"""


def test_a_feature_request_passes():
    assert lint.instruction_issues(FEATURE_REQUEST) == []


def test_code_examples_are_not_linted():
    text = "Use it like this:\n\n```python\nwidth = int(value) - 6 - pad\n```\n"
    assert lint.instruction_issues(text) == []


def test_long_input_output_enumerations_are_flagged():
    pairs = "\n".join(f"- `{i}KB` -> `{i * 1000}`" for i in range(1, 9))
    assert any("input/output pairs" in i for i in lint.instruction_issues(pairs))
