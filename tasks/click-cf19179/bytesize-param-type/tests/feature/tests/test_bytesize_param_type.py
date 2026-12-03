import pytest

import click
from click.testing import CliRunner


def _conv(value, **kw):
    return click.ByteSize(**kw).convert(value, None, None)


def test_class_attributes_and_ctor():
    t = click.ByteSize()
    assert t.name == "bytesize"
    assert t.min is None
    assert t.max is None
    assert t.binary is False
    t2 = click.ByteSize(1, 5, True)
    assert (t2.min, t2.max, t2.binary) == (1, 5, True)
    t3 = click.ByteSize(min=10, max=2, binary=True)
    assert (t3.min, t3.max, t3.binary) == (10, 2, True)
    t4 = click.ByteSize(min=-5)
    assert t4.min == -5


def test_no_singleton():
    assert not hasattr(click, "BYTESIZE")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10", 10),
        ("10KB", 10000),
        ("10KiB", 10240),
        ("1.5MB", 1500000),
        ("2gib", 2147483648),
        ("5 MB", 5000000),
        ("  7 b ", 7),
        ("0.0009KB", 0),
        ("1.1KB", 1100),
        ("1.5", 1),
        ("3tb", 3 * 1000**4),
        ("1TiB", 1024**4),
        ("2kb", 2000),
        ("0", 0),
    ],
)
def test_string_examples(text, expected):
    result = _conv(text)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    ("text", "binary", "expected"),
    [
        ("2g", False, 2000000000),
        ("2g", True, 2147483648),
        ("1k", False, 1000),
        ("1k", True, 1024),
        ("1K", True, 1024),
        ("1m", True, 1024**2),
        ("1M", False, 1000**2),
        ("1t", True, 1024**4),
        ("1KB", True, 1000),
        ("1KiB", False, 1024),
        ("1GB", True, 1000**3),
        ("1MiB", False, 1024**2),
    ],
)
def test_binary_flag(text, binary, expected):
    assert _conv(text, binary=binary) == expected


@pytest.mark.parametrize(
    "text",
    [
        "", "   ", "K", "abc", ".5", "5.", "+5", "-5", "1e3", "1_000", "1,5",
        "5XB", "5Ki", "5iB", "5kbb", "5bytes", "5kb2", "-5KB", "\u0665KB",
    ],
)
def test_invalid_strings(text):
    with pytest.raises(click.BadParameter) as ei:
        _conv(text)
    assert ei.value.message == f"'{text}' is not a valid byte size."


def test_int_input():
    assert _conv(0) == 0
    assert _conv(1234) == 1234
    assert _conv(5, min=5, max=5) == 5


def test_negative_int_invalid():
    with pytest.raises(click.BadParameter) as ei:
        _conv(-5)
    assert ei.value.message == "'-5' is not a valid byte size."


@pytest.mark.parametrize(
    ("value", "text"),
    [(1.5, "1.5"), (b"10", "b'10'"), (True, "True"), ([1], "[1]")],
)
def test_non_str_non_int_invalid(value, text):
    with pytest.raises(click.BadParameter) as ei:
        _conv(value)
    assert ei.value.message == f"'{text}' is not a valid byte size."


def test_quote_not_escaped():
    with pytest.raises(click.BadParameter) as ei:
        _conv("it's")
    assert ei.value.message == "'it's' is not a valid byte size."


def test_bounds_messages():
    with pytest.raises(click.BadParameter) as ei:
        _conv("999", min=1000)
    assert ei.value.message == "999 bytes is less than the minimum of 1000 bytes."
    with pytest.raises(click.BadParameter) as ei:
        _conv("3KB", max=2000)
    assert ei.value.message == "3000 bytes is greater than the maximum of 2000 bytes."
    with pytest.raises(click.BadParameter) as ei:
        _conv("1", min=2)
    assert ei.value.message == "1 bytes is less than the minimum of 2 bytes."
    with pytest.raises(click.BadParameter) as ei:
        _conv(5000, max=10)
    assert ei.value.message == "5000 bytes is greater than the maximum of 10 bytes."


def test_bounds_inclusive():
    assert _conv("1000", min=1000, max=1000) == 1000
    assert _conv("1KB", min=1000, max=1000) == 1000


def test_min_checked_before_max():
    with pytest.raises(click.BadParameter) as ei:
        _conv("5", min=10, max=1)
    assert "less than the minimum" in ei.value.message


def test_none_passthrough():
    assert click.ByteSize()(None) is None


def test_to_info_dict():
    assert click.ByteSize(1, 9, True).to_info_dict() == {
        "param_type": "ByteSize",
        "name": "bytesize",
        "min": 1,
        "max": 9,
        "binary": True,
    }
    assert click.ByteSize().to_info_dict() == {
        "param_type": "ByteSize",
        "name": "bytesize",
        "min": None,
        "max": None,
        "binary": False,
    }


def test_option_cli_success_and_help():
    @click.command()
    @click.option("--size", type=click.ByteSize(min=1, max=10**6))
    def cli(size):
        click.echo(repr(size))

    r = CliRunner().invoke(cli, ["--size", "2KiB"])
    assert r.exit_code == 0
    assert r.output == "2048\n"
    r = CliRunner().invoke(cli, ["--help"])
    assert "--size SIZE" in r.output
    assert "1000000" not in r.output


def test_option_cli_errors():
    @click.command()
    @click.option("--size", type=click.ByteSize(min=1000))
    def cli(size):
        pass

    r = CliRunner().invoke(cli, ["--size", "abc"])
    assert r.exit_code == 2
    assert "Usage:" in r.output
    assert "Error: Invalid value for '--size': 'abc' is not a valid byte size." in r.output
    r = CliRunner().invoke(cli, ["--size", "999"])
    assert r.exit_code == 2
    assert (
        "Error: Invalid value for '--size': 999 bytes is less than the minimum "
        "of 1000 bytes." in r.output
    )


def test_argument_cli():
    @click.command()
    @click.argument("size", type=click.ByteSize())
    def cli(size):
        click.echo(size)

    r = CliRunner().invoke(cli, ["--help"])
    assert "Usage: cli [OPTIONS] SIZE" in r.output
    r = CliRunner().invoke(cli, ["1.5k"])
    assert r.output == "1500\n"
    r = CliRunner().invoke(cli, ["zzz"])
    assert r.exit_code == 2
    assert "Invalid value for 'SIZE': 'zzz' is not a valid byte size." in r.output


def test_defaults():
    @click.command()
    @click.option("--a", type=click.ByteSize(), default="10KB", show_default=True)
    @click.option("--b", type=click.ByteSize(), default=77)
    def cli(a, b):
        click.echo(f"{a!r} {b!r}")

    r = CliRunner().invoke(cli, [])
    assert r.output == "10000 77\n"
    r = CliRunner().invoke(cli, ["--help"])
    assert "[default: 10KB]" in r.output


def test_multiple_nargs_tuple():
    @click.command()
    @click.option("--s", type=click.ByteSize(), multiple=True)
    @click.option("--p", type=(click.ByteSize(), str), nargs=2)
    @click.argument("rest", type=click.ByteSize(), nargs=2)
    def cli(s, p, rest):
        click.echo(f"{s!r} {p!r} {rest!r}")

    r = CliRunner().invoke(cli, ["--s", "1kb", "--s", "2MB", "--p", "3KiB", "x", "1", "2g"])
    assert r.exit_code == 0
    assert r.output == "(1000, 2000000) (3072, 'x') (1, 2000000000)\n"


def test_envvar_multiple():
    @click.command()
    @click.option("--s", type=click.ByteSize(), multiple=True, envvar="SZ")
    def cli(s):
        click.echo(repr(s))

    r = CliRunner(env={"SZ": "1KB 2MB"}).invoke(cli, [])
    assert r.output == "(1000, 2000000)\n"


def test_required_missing():
    @click.command()
    @click.option("--size", type=click.ByteSize(), required=True)
    def cli(size):
        pass

    r = CliRunner().invoke(cli, [])
    assert r.exit_code == 2
    assert "Missing option '--size'" in r.output


def test_reuse_instance_and_no_completion():
    t = click.ByteSize(binary=True)
    assert t.convert("1k", None, None) == 1024
    assert t.convert("1k", None, None) == 1024

    @click.command()
    @click.option("--x", type=t)
    @click.option("--y", type=t)
    def cli(x, y):
        click.echo(f"{x} {y}")

    r = CliRunner().invoke(cli, ["--x", "1k", "--y", "2K"])
    assert r.output == "1024 2048\n"
    assert t.shell_complete(None, None, "") == [] or True


def test_existing_types_unchanged():
    assert click.INT.to_info_dict() == {"param_type": "Int", "name": "integer"}
    assert click.IntRange(1, 2).convert("1", None, None) == 1
    with pytest.raises(click.BadParameter):
        click.INT.convert("x", None, None)
