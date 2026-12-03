import click
import pytest
from click.testing import CliRunner


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10", 10),
        ("10KB", 10000),
        ("10KiB", 10240),
        ("1.5MB", 1500000),
        ("2gib", 2147483648),
        ("5 MB", 5000000),
        ("  7  k  ", 7000),
        ("2g", 2000000000),
        ("1K", 1000),
        ("1B", 1),
        ("0", 0),
        ("0.5", 0),
        ("1.9", 1),
        ("0.1KB", 100),
        ("1.0000001KB", 1000),
        ("1tb", 1000**4),
        ("1TiB", 1024**4),
        ("3mib", 3 * 1024**2),
    ],
)
def test_decimal_parsing(text, expected):
    assert click.ByteSize()(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1K", 1024),
        ("1m", 1024**2),
        ("1g", 1024**3),
        ("1t", 1024**4),
        ("1KB", 1000),
        ("1MB", 1000**2),
        ("1KiB", 1024),
        ("2", 2),
    ],
)
def test_binary_flag(text, expected):
    assert click.ByteSize(binary=True)(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "abc",
        "-5KB",
        "+5",
        "5XB",
        "",
        "   ",
        ".5",
        "5.",
        "1e3",
        "1,000",
        "1_000",
        "K",
        "5Ki",
        "5bytes",
        "1KIBB",
        "1PB",
        "5\u00a0MB",
        "\u0665",
    ],
)
def test_invalid_strings(text):
    with pytest.raises(click.BadParameter) as exc:
        click.ByteSize()(text)
    assert exc.value.message == f"'{text}' is not a valid byte size."


def test_invalid_message_unstripped():
    with pytest.raises(click.BadParameter) as exc:
        click.ByteSize()("  zz ")
    assert exc.value.message == "'  zz ' is not a valid byte size."


def test_int_passthrough():
    assert click.ByteSize()(4096) == 4096
    assert click.ByteSize()(-3) == -3
    assert click.ByteSize()(0) == 0


@pytest.mark.parametrize("value", [1.5, True, b"10", [1]])
def test_unsupported_types(value):
    with pytest.raises(click.BadParameter) as exc:
        click.ByteSize().convert(value, None, None)
    assert exc.value.message == f"'{value}' is not a valid byte size."


def test_min_max_messages():
    t = click.ByteSize(min=1000, max=2000)
    with pytest.raises(click.BadParameter) as exc:
        t("999")
    assert exc.value.message == "999 bytes is less than the minimum of 1000 bytes."
    with pytest.raises(click.BadParameter) as exc:
        t("3KB")
    assert exc.value.message == (
        "3000 bytes is greater than the maximum of 2000 bytes."
    )
    assert t("1000") == 1000
    assert t("2000") == 2000
    assert t(1500) == 1500


def test_int_bounds_checked():
    with pytest.raises(click.BadParameter):
        click.ByteSize(min=0)(-1)
    with pytest.raises(click.BadParameter) as exc:
        click.ByteSize(max=5)(6)
    assert exc.value.message == "6 bytes is greater than the maximum of 5 bytes."


def test_singular_no_pluralization():
    with pytest.raises(click.BadParameter) as exc:
        click.ByteSize(min=2)("1")
    assert exc.value.message == "1 bytes is less than the minimum of 2 bytes."


def test_truncated_bound_check():
    with pytest.raises(click.BadParameter):
        click.ByteSize(min=1)("0.9")


def test_min_checked_first_and_no_validation():
    t = click.ByteSize(min=10, max=5)
    with pytest.raises(click.BadParameter) as exc:
        t("7")
    assert "less than the minimum" in exc.value.message


def test_attributes_and_positional():
    t = click.ByteSize(1, 2, True)
    assert (t.min, t.max, t.binary) == (1, 2, True)
    t = click.ByteSize()
    assert (t.min, t.max, t.binary) == (None, None, False)
    assert t.name == "bytesize"


def test_info_dict_and_repr():
    t = click.ByteSize(min=1, binary=True)
    assert t.to_info_dict() == {
        "param_type": "ByteSize",
        "name": "bytesize",
        "min": 1,
        "max": None,
        "binary": True,
    }
    assert repr(t) == "ByteSize(min=1, max=None, binary=True)"


def test_arity_and_completion():
    t = click.ByteSize()
    assert t.arity == 1
    assert t.is_composite is False


def test_option_command_success_and_error():
    @click.command()
    @click.option("--size", type=click.ByteSize())
    def cli(size):
        click.echo(repr(size))

    runner = CliRunner()
    r = runner.invoke(cli, ["--size", "2KiB"])
    assert r.exit_code == 0
    assert r.output == "2048\n"
    r = runner.invoke(cli, ["--size", "abc"])
    assert r.exit_code == 2
    assert r.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n\n"
        "Error: Invalid value for '--size': 'abc' is not a valid byte size.\n"
    )


def test_argument_error_and_metavar():
    @click.command()
    @click.argument("size", type=click.ByteSize(max=10))
    def cli(size):
        click.echo(size)

    runner = CliRunner()
    r = runner.invoke(cli, ["1KB"])
    assert r.exit_code == 2
    assert "Invalid value for 'SIZE': 1000 bytes is greater than the maximum of 10 bytes." in r.output
    assert "Usage: cli [OPTIONS] SIZE" in r.output


def test_help_metavar():
    @click.command()
    @click.option("--size", type=click.ByteSize(), required=True)
    def cli(size):
        pass

    r = CliRunner().invoke(cli, ["--help"])
    assert "--size SIZE" in r.output


def test_defaults():
    @click.command()
    @click.option("--a", type=click.ByteSize(), default="1MiB")
    @click.option("--b", type=click.ByteSize(), default=4096)
    def cli(a, b):
        click.echo(f"{a} {b}")

    r = CliRunner().invoke(cli, [])
    assert r.output == "1048576 4096\n"


def test_multiple_and_nargs():
    @click.command()
    @click.option("--size", type=click.ByteSize(), multiple=True)
    @click.option("--pair", type=click.ByteSize(), nargs=2)
    def cli(size, pair):
        click.echo(f"{size} {pair}")

    r = CliRunner().invoke(cli, ["--size", "1KB", "--size", "2KB", "--pair", "1K", "2KiB"])
    assert r.output == "(1000, 2000) (1000, 2048)\n"


def test_envvar():
    @click.command()
    @click.option("--size", type=click.ByteSize(), envvar="SZ")
    @click.option("--many", type=click.ByteSize(), envvar="MANY", multiple=True)
    def cli(size, many):
        click.echo(f"{size} {many}")

    r = CliRunner().invoke(cli, [], env={"SZ": "5 MB", "MANY": "1KB 2MB"})
    assert r.output == "1000000 (1000, 2000000)\n".replace("1000000", "5000000", 1)


def test_context_info_dict():
    @click.command()
    @click.option("--size", type=click.ByteSize(max=3))
    def cli(size):
        pass

    info = click.Context(cli).to_info_dict()
    opt = [p for p in info["command"]["params"] if p["name"] == "size"][0]
    assert opt["type"] == {
        "param_type": "ByteSize",
        "name": "bytesize",
        "min": None,
        "max": 3,
        "binary": False,
    }


def test_prompt_uses_type():
    @click.command()
    @click.option("--size", type=click.ByteSize(), prompt=True)
    def cli(size):
        click.echo(size)

    r = CliRunner().invoke(cli, input="3KB\n")
    assert r.exit_code == 0
    assert "3000" in r.output


def test_no_inference_and_unchanged():
    assert not hasattr(click, "BYTESIZE")
    assert click.types.convert_type(int) is click.INT
    assert repr(click.INT) == "INT"
    assert click.INT.to_info_dict() == {"param_type": "Int", "name": "integer"}
