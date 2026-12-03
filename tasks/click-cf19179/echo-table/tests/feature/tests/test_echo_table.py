import io

import pytest

import click
from click.testing import CliRunner


def run(*args, **kwargs):
    """Call echo_table inside a command and return the output."""

    @click.command()
    def cmd():
        click.echo_table(*args, **kwargs)

    result = CliRunner().invoke(cmd, [])
    assert result.exception is None, result.exception
    return result.output


def test_exported():
    assert callable(click.echo_table)
    assert "echo_table" in dir(click)


def test_basic_left():
    assert run([["a", "bb"], ["ccc", "d"]]) == "a    bb\nccc  d\n"


def test_returns_none():
    buf = io.StringIO()
    assert click.echo_table([["a"]], file=buf) is None
    assert buf.getvalue() == "a\n"


def test_headers_and_right_align():
    out = run(
        [["apple", 3], ["fig", 12]],
        headers=["Name", "Qty"],
        align=["left", "right"],
    )
    assert out == "Name   Qty\n-----  ---\napple    3\nfig     12\n"


def test_center_odd_pad_extra_right_stripped():
    assert run([["a"], ["abcd"]], align=["center"]) == " a\nabcd\n"


def test_center_in_middle_column():
    out = run([["a", "x"], ["abcd", "y"]], align=["center", "left"])
    assert out == " a    x\nabcd  y\n"


def test_center_even_pad():
    out = run([["ab", "x"], ["abcdef", "y"]], align=["center"])
    assert out == "  ab    x\nabcdef  y\n"


def test_ragged_rows_padded():
    assert run([["a", "b", "c"], ["d"]]) == "a  b  c\nd\n"


@pytest.mark.parametrize(
    ("sep", "expected"),
    [(" | ", "a | b\nc | d\n"), ("", "ab\ncd\n"), ("-", "a-b\nc-d\n")],
)
def test_custom_sep(sep, expected):
    assert run([["a", "b"], ["c", "d"]], sep=sep) == expected


def test_none_and_ints_stringified():
    assert run([["x", None]]) == "x  None\n"


def test_empty_rows_with_headers():
    assert run([], headers=["A", "BB"]) == "A  BB\n-  --\n"


@pytest.mark.parametrize(
    ("rows", "headers"),
    [([], None), ([], []), ([[], ()], None), ([[], ()], [])],
)
def test_nothing_printed(rows, headers):
    assert run(rows, headers=headers) == ""


def test_generator_rows():
    gen = ([str(i), i * 10] for i in range(1, 3))
    assert run(gen) == "1  10\n2  20\n"


def test_short_headers_extend_with_empty_cells():
    out = run([["a", "b", "c"]], headers=["H"])
    assert out == "H\n-  -  -\na  b  c\n"


def test_long_headers_pad_rows():
    out = run([["a"]], headers=["H1", "H2"])
    assert out == "H1  H2\n--  --\na\n"


def test_align_shorter_than_columns():
    out = run([["a", "b"], ["ccc", "dd"]], align=["right"])
    assert out == "  a  b\nccc  dd\n"


def test_align_longer_than_columns_ok():
    out = run([["a"], ["bb"]], align=["right", "left", "center"])
    assert out == " a\nbb\n"


@pytest.mark.parametrize(
    ("align", "msg"),
    [
        (["x"], "Invalid alignment 'x'."),
        (["Left"], "Invalid alignment 'Left'."),
        (["left", "Right"], "Invalid alignment 'Right'."),
        ([3], "Invalid alignment 3."),
        (["left", " left"], "Invalid alignment ' left'."),
        ("right", "Invalid alignment 'r'."),
        (["left", "right", "bogus"], "Invalid alignment 'bogus'."),
    ],
)
def test_invalid_align(align, msg):
    buf = io.StringIO()
    with pytest.raises(ValueError) as exc:
        click.echo_table([["a", "b"]], align=align, file=buf)
    assert str(exc.value) == msg
    assert buf.getvalue() == ""


def test_invalid_align_checked_even_if_empty():
    with pytest.raises(ValueError, match="Invalid alignment 'nope'."):
        click.echo_table([], align=["nope"])


def test_first_invalid_reported():
    with pytest.raises(ValueError) as exc:
        click.echo_table([["a"]], align=["up", "down"])
    assert str(exc.value) == "Invalid alignment 'up'."


def test_empty_row_is_empty_line():
    assert run([["a"], [""], ["b"]]) == "a\n\nb\n"


def test_trailing_whitespace_stripped():
    assert run([["a", "b "], ["c", "d"]]) == "a  b\nc  d\n"


def test_ansi_color_true_keeps_codes_and_width():
    red = click.style("ab", fg="red")
    buf = io.StringIO()
    click.echo_table([[red, "x"], ["abcd", "y"]], file=buf, color=True)
    assert buf.getvalue() == f"{red}    x\nabcd  y\n"


def test_ansi_color_false_strips_codes():
    red = click.style("ab", fg="red")
    buf = io.StringIO()
    click.echo_table([[red, "x"], ["abcd", "y"]], file=buf, color=False)
    assert buf.getvalue() == "ab    x\nabcd  y\n"


def test_ansi_color_none_stripped_under_runner():
    red = click.style("ab", fg="red")
    assert run([[red, "x"], ["abcd", "y"]]) == "ab    x\nabcd  y\n"


def test_ansi_right_align():
    red = click.style("ab", fg="red")
    buf = io.StringIO()
    click.echo_table([[red], ["abcd"]], align=["right"], file=buf, color=True)
    assert buf.getvalue() == f"  {red}\nabcd\n"


def test_err_true():
    @click.command()
    def cmd():
        click.echo_table([["a", "b"]], err=True)

    result = CliRunner().invoke(cmd, [])
    assert result.stderr == "a  b\n"
    assert result.stdout == ""


def test_file_param():
    buf = io.StringIO()
    click.echo_table([["a", "b"]], headers=["x", "y"], file=buf)
    assert buf.getvalue() == "x  y\n-  -\na  b\n"


def test_independent_calls():
    buf = io.StringIO()
    click.echo_table([["a"]], headers=["LONGER"], file=buf)
    click.echo_table([["a"]], file=buf)
    assert buf.getvalue() == "LONGER\n------\na\na\n"


def test_header_aligned_like_rows():
    out = run([["1"], ["1000"]], headers=["N"], align=["right"])
    assert out == "   N\n----\n   1\n1000\n"


def test_guard_echo_and_style_unchanged(runner):
    @click.command()
    def cmd():
        click.echo(click.style("hi", fg="red"))

    result = runner.invoke(cmd, [])
    assert result.output == "hi\n"
    assert click.unstyle(click.style("x", bold=True)) == "x"
