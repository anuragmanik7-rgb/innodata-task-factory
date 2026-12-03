import io

import pytest

import click
from click.testing import CliRunner


def run(*args, **kwargs):
    buf = io.StringIO()
    click.echo_table(*args, file=buf, **kwargs)
    return buf.getvalue()


def test_basic_left():
    assert run([["a", "bb"], ["ccc", "d"]]) == "a    bb\nccc  d\n"


def test_returns_none():
    buf = io.StringIO()
    assert click.echo_table([["a"]], file=buf) is None


def test_exported():
    assert click.echo_table is click.termui.echo_table


def test_headers_right_align():
    out = run([[1, 22]], headers=["id", "name"], align=["right"])
    assert out == "id  name\n--  ----\n 1  22\n"


def test_center_and_sep():
    out = run(
        [["x", "y"]],
        headers=["abcd", "e"],
        align=["center", "right"],
        sep=" | ",
    )
    assert out == "abcd | e\n---- | -\n x   | y\n"


def test_center_odd_extra_on_right():
    out = run([["a"], ["bcdef"]], align=["center"], sep="|")
    assert out == "  a\nbcdef\n"
    out = run([["ab"], ["cdefg"]], align=["center"], sep="|")
    assert out == " ab\ncdefg\n"


def test_center_with_following_column():
    out = run([["a", "z"], ["bcde", "z"]], align=["center"], sep="|")
    assert out == " a  |z\nbcde|z\n"


def test_short_row_padded():
    assert run([["a"], ["b", "c", "d"]]) == "a\nb  c  d\n"


def test_none_and_int_cells():
    assert run([[None, 5]]) == "None  5\n"


def test_empty_string_cell():
    assert run([["", "x"], ["abc", "y"]]) == "     x\nabc  y\n"


def test_generator_rows():
    out = run((r for r in [["a", "b"], ["c", "d"]]))
    assert out == "a  b\nc  d\n"


def test_headers_shorter_than_row():
    out = run([["a", "b", "c"]], headers=["h"])
    assert out == "h\n-  -  -\na  b  c\n"


def test_headers_longer_than_rows():
    out = run([["a"]], headers=["h1", "h2"])
    assert out == "h1  h2\n--  --\na\n"


def test_align_shorter_defaults_left():
    out = run([["a", "b"], ["ccc", "ddd"]], align=["right"])
    assert out == "  a  b\nccc  ddd\n"


def test_align_extra_ignored_but_validated():
    assert run([["a"], ["bb"]], align=["right", "left"]) == " a\nbb\n"
    with pytest.raises(ValueError, match="Invalid alignment 'top'."):
        run([["a"]], align=["left", "top"])


@pytest.mark.parametrize("bad", ["top", "Left", ""])
def test_invalid_alignment_message(bad):
    buf = io.StringIO()
    with pytest.raises(ValueError) as ei:
        click.echo_table([["a"]], align=[bad], file=buf)
    assert str(ei.value) == f"Invalid alignment '{bad}'."
    assert buf.getvalue() == ""


def test_invalid_first_reported_and_empty_rows():
    with pytest.raises(ValueError) as ei:
        run([], align=["foo", "bar"])
    assert str(ei.value) == "Invalid alignment 'foo'."


def test_empty_rows_no_headers():
    assert run([]) == ""


def test_empty_rows_with_headers():
    assert run([], headers=["ab", "c"]) == "ab  c\n--  -\n"


def test_empty_headers_list():
    assert run([], headers=[]) == "\n\n"


def test_single_empty_row():
    assert run([[]]) == "\n"


def test_whitespace_cell_stripped_at_end():
    assert run([["a", "  "], ["b", "c"]]) == "a\nb  c\n"


def test_styled_cells_width_and_color_stripped():
    runner = CliRunner()

    @click.command()
    def cli():
        click.echo_table(
            [[click.style("a", fg="red"), "x"], ["bbb", "y"]], align=["right"]
        )

    result = runner.invoke(cli, [])
    assert result.output == "  a  x\nbbb  y\n"


def test_color_true_keeps_ansi():
    styled = click.style("a", fg="red")
    out = run([[styled, "x"], ["bbb", "y"]], color=True)
    assert out == f"{styled}    x\nbbb  y\n"


def test_color_false_strips_ansi():
    styled = click.style("a", fg="red")
    out = run([[styled, "x"]], color=False)
    assert out == "a  x\n"


def test_err_true(capsys):
    click.echo_table([["a", "b"]], err=True)
    cap = capsys.readouterr()
    assert cap.err == "a  b\n"
    assert cap.out == ""


def test_default_stdout(capsys):
    click.echo_table([["a", "b"]])
    cap = capsys.readouterr()
    assert cap.out == "a  b\n"
    assert cap.err == ""


def test_guard_echo_unchanged():
    buf = io.StringIO()
    click.echo("hi", file=buf)
    assert buf.getvalue() == "hi\n"
