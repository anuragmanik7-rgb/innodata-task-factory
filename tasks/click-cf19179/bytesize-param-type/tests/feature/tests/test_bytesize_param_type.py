import pytest

import click
from click.testing import CliRunner


def conv(value, **kw):
    return click.ByteSize(**kw).convert(value, None, None)


def test_constructor_stores_attributes():
    t = click.ByteSize(1, 2, True)
    assert t.min == 1
    assert t.max == 2
    assert t.binary is True
    t = click.ByteSize(min=5, max=3)
    assert (t.min, t.max, t.binary) == (5, 3, False)


def test_defaults_and_name():
    t = click.ByteSize()
    assert t.min is None
    assert t.max is None
    assert t.binary is False
    assert t.name == "bytesize"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10", 10),
        ("0", 0),
        ("010", 10),
        ("10KB", 10000),
        ("10KiB", 10240),
        ("1.5MB", 1500000),
        ("2gib", 2147483648),
        ("5 MB", 5000000),
        ("  5\tMB  ", 5000000),
        ("5 \t\n MB", 5000000),
        ("5b", 5),
        ("1TiB", 1099511627776),
        ("1Kb", 1000),
        ("1kB", 1000),
        ("1KB", 1000),
        ("3tb", 3 * 1000**4),
    ],
)
def test_valid_strings(text, expected):
    result = conv(text)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    ("text", "expected"),
    [("2g", 2000000000), ("1k", 1000), ("1m", 10**6), ("1t", 10**12)],
)
def test_bare_letters_decimal(text, expected):
    assert conv(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2g", 2147483648),
        ("1k", 1024),
        ("1M", 1024**2),
        ("1t", 1024**4),
        ("1kb", 1000),
        ("1MB", 10**6),
        ("1KiB", 1024),
        ("1b", 1),
    ],
)
def test_binary_flag(text, expected):
    assert conv(text, binary=True) == expected


def test_binary_false_kib_still_1024():
    assert conv("1KiB", binary=False) == 1024


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.15KB", 1150),
        ("0.1KB", 100),
        ("9007199254740993", 9007199254740993),
        ("1.5B", 1),
        ("0.9", 0),
        ("2.9999999", 2),
        ("99999999999999999999999TB", 99999999999999999999999 * 1000**4),
    ],
)
def test_exact_and_truncation(text, expected):
    assert conv(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "abc", "", "   ", "KB", "5 K B", "5KBB", "5Ki", "5ib", "5PB", "5XB",
        ".5", "5.", "1e3", "+5", "1_000", "-5", "-5KB", "1 .5", "1. 5",
    ],
)
def test_invalid_strings(text):
    with pytest.raises(click.BadParameter) as ei:
        conv(text)
    assert ei.value.message == f"'{text}' is not a valid byte size."


def test_invalid_message_unstripped():
    with pytest.raises(click.BadParameter) as ei:
        conv("  abc ")
    assert ei.value.message == "'  abc ' is not a valid byte size."


def test_int_passthrough():
    assert conv(4096) == 4096
    assert conv(-7) == -7
    assert conv(0) == 0


@pytest.mark.parametrize("value", [1.5, [1]])
def test_other_types_invalid(value):
    with pytest.raises(click.BadParameter) as ei:
        conv(value)
    assert ei.value.message == f"'{value}' is not a valid byte size."


def test_none_returns_none():
    assert click.ByteSize()(None) is None


def test_bounds():
    t = click.ByteSize(min=1000, max=2000)
    assert t.convert("1000", None, None) == 1000
    assert t.convert("2000", None, None) == 2000
    with pytest.raises(click.BadParameter) as ei:
        t.convert("999", None, None)
    assert ei.value.message == "999 bytes is less than the minimum of 1000 bytes."
    with pytest.raises(click.BadParameter) as ei:
        t.convert("3KB", None, None)
    assert ei.value.message == "3000 bytes is greater than the maximum of 2000 bytes."
    with pytest.raises(click.BadParameter):
        t.convert(5, None, None)
    with pytest.raises(click.BadParameter):
        t.convert(5000, None, None)


def test_bound_after_truncation_and_plural():
    with pytest.raises(click.BadParameter) as ei:
        conv("0.5", min=1)
    assert ei.value.message == "0 bytes is less than the minimum of 1 bytes."


def test_negative_text_ignores_bounds():
    with pytest.raises(click.BadParameter) as ei:
        conv("-5", min=1)
    assert ei.value.message == "'-5' is not a valid byte size."


def test_metavar_and_help():
    assert click.ByteSize(min=1, binary=True).get_metavar(None, None) == "SIZE"

    @click.command()
    @click.option("--size", type=click.ByteSize())
    def cli(size):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert "--size SIZE" in result.output


def test_to_info_dict():
    assert click.ByteSize(min=1, max=2, binary=True).to_info_dict() == {
        "param_type": "ByteSize",
        "name": "bytesize",
        "min": 1,
        "max": 2,
        "binary": True,
    }
    d = click.ByteSize().to_info_dict()
    assert d["min"] is None and d["max"] is None and d["binary"] is False


def test_command_success_and_error():
    @click.command()
    @click.option("--size", type=click.ByteSize())
    def cli(size):
        click.echo(repr(size))

    r = CliRunner().invoke(cli, ["--size", "2KiB"])
    assert r.exit_code == 0
    assert r.output == "2048\n"
    r = CliRunner().invoke(cli, ["--size", "abc"])
    assert r.exit_code == 2
    assert "Error: Invalid value for '--size': 'abc' is not a valid byte size." in r.output


def test_command_bound_error():
    @click.command()
    @click.option("--size", type=click.ByteSize(max=2000))
    def cli(size):
        pass

    r = CliRunner().invoke(cli, ["--size", "3KB"])
    assert r.exit_code == 2
    assert (
        "Error: Invalid value for '--size': 3000 bytes is greater than "
        "the maximum of 2000 bytes."
    ) in r.output


def test_defaults():
    @click.command()
    @click.option("--a", type=click.ByteSize(), default="10KB")
    @click.option("--b", type=click.ByteSize(), default=4096)
    def cli(a, b):
        click.echo(f"{a} {b}")

    r = CliRunner().invoke(cli, [])
    assert r.output == "10000 4096\n"


def test_int_default_bounds_apply():
    @click.command()
    @click.option("--b", type=click.ByteSize(min=5000), default=4096)
    def cli(b):
        pass

    r = CliRunner().invoke(cli, [])
    assert r.exit_code == 2


def test_envvar_scalar_and_split():
    @click.command()
    @click.option("--s", type=click.ByteSize(), envvar="SZ")
    @click.option("--m", type=click.ByteSize(), envvar="SZM", multiple=True)
    def cli(s, m):
        click.echo(f"{s} {m}")

    r = CliRunner().invoke(cli, [], env={"SZ": "5 MB", "SZM": "1KB 2KB"})
    assert r.output == "5000000 (1000, 2000)\n"
    r = CliRunner().invoke(cli, [], env={"SZM": "5 MB"})
    assert r.exit_code == 2


def test_multiple_and_nargs():
    @click.command()
    @click.option("--m", type=click.ByteSize(), multiple=True)
    @click.option("--n", type=click.ByteSize(), nargs=2)
    def cli(m, n):
        click.echo(f"{m} {n}")

    r = CliRunner().invoke(cli, ["--m", "1KB", "--m", "1KiB", "--n", "1", "2"])
    assert r.output == "(1000, 1024) (1, 2)\n"
    r = CliRunner().invoke(cli, ["--m", "1KB", "--m", "bad", "--m", "worse"])
    assert r.exit_code == 2
    assert "'bad' is not a valid byte size." in r.output


def test_required_missing():
    @click.command()
    @click.option("--size", type=click.ByteSize(), required=True)
    def cli(size):
        pass

    r = CliRunner().invoke(cli, [])
    assert r.exit_code == 2
    assert "Missing option '--size'" in r.output


def test_shell_complete_empty():
    t = click.ByteSize()
    assert t.shell_complete(None, None, "1") == []


def test_no_singleton_and_no_inference():
    assert not hasattr(click, "BYTESIZE")
    assert not isinstance(click.types.convert_type(int), click.ByteSize)


def test_guard_int_range_unchanged():
    assert click.IntRange(1, 5).convert("3", None, None) == 3
    assert click.INT.to_info_dict()["param_type"] == "Int"
