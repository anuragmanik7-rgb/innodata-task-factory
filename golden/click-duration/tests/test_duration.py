import click
import pytest
from click.testing import CliRunner


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("90", 90.0),
        ("0", 0.0),
        ("90s", 90.0),
        ("0s", 0.0),
        ("5m", 300.0),
        ("2h", 7200.0),
        ("1d", 86400.0),
        ("1h30m", 5400.0),
        ("1.5h", 5400.0),
        ("0.5m", 30.0),
        ("30m1h", 5400.0),
        ("1d2h3m4s", 93784.0),
        ("  45s  ", 45.0),
        ("2.5", 2.5),
    ],
)
def test_convert_valid(text, seconds):
    result = click.Duration().convert(text, None, None)
    assert isinstance(result, float)
    assert result == pytest.approx(seconds)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "abc",
        "5x",
        "h",
        "-5s",
        "-5",
        "1h1h",
        "5m5m",
        "5S",
        "1H",
        "1 h",
        "1h 30m",
        "1.s",
        ".5s",
        "1e3",
        "1h30",
        "nan",
        "inf",
    ],
)
def test_convert_invalid(text):
    with pytest.raises(click.BadParameter) as excinfo:
        click.Duration().convert(text, None, None)

    assert "is not a valid duration" in excinfo.value.format_message()


def test_convert_numbers_as_seconds():
    for number, seconds in [(0, 0.0), (5, 5.0), (2.5, 2.5)]:
        result = click.Duration().convert(number, None, None)
        assert isinstance(result, float)
        assert result == seconds


def test_convert_negative_number_fails():
    with pytest.raises(click.BadParameter):
        click.Duration().convert(-1, None, None)


def test_exported():
    assert click.Duration is click.types.Duration
    assert issubclass(click.Duration, click.ParamType)


def test_info_dict():
    assert click.Duration().to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
    }


def test_option_value():
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        click.echo(repr(timeout))

    runner = CliRunner()
    result = runner.invoke(cli, ["--timeout", "1h30m"])
    assert result.exit_code == 0
    assert result.output.strip() == "5400.0"


def test_option_default_string():
    @click.command()
    @click.option("--timeout", type=click.Duration(), default="2m")
    def cli(timeout):
        click.echo(repr(timeout))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output.strip() == "120.0"


def test_option_default_number():
    @click.command()
    @click.option("--timeout", type=click.Duration(), default=15)
    def cli(timeout):
        click.echo(repr(timeout))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output.strip() == "15.0"


def test_option_invalid_value():
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        click.echo(repr(timeout))

    result = CliRunner().invoke(cli, ["--timeout", "5x"])
    assert result.exit_code == 2
    assert "Invalid value for '--timeout'" in result.output
    assert "'5x' is not a valid duration." in result.output


def test_argument_value():
    @click.command()
    @click.argument("wait", type=click.Duration())
    def cli(wait):
        click.echo(repr(wait))

    result = CliRunner().invoke(cli, ["1d"])
    assert result.exit_code == 0
    assert result.output.strip() == "86400.0"


def test_help_metavar():
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "--timeout DURATION" in result.output
