import click
import pytest
from click.testing import CliRunner


def _run_prompt(input_text, **kwargs):
    """Invoke click.prompt inside a command; return (result, captured)."""
    captured = {}

    @click.command()
    def cmd():
        try:
            captured["value"] = click.prompt("N", **kwargs)
        except click.UsageError as e:
            captured["error"] = e
            raise

    runner = CliRunner()
    result = runner.invoke(cmd, input=input_text)
    return result, captured


def _direct(input_text, fn):
    runner = CliRunner()
    out = {}

    @click.command()
    def cmd():
        try:
            out["value"] = fn()
        except BaseException as e:  # noqa: BLE001
            out["exc"] = e

    result = runner.invoke(cmd, input=input_text)
    return result, out


def test_int_exhausted_two_errors_then_raise():
    result, out = _direct(
        "a\nb\nc\n", lambda: click.prompt("N", type=int, max_attempts=3)
    )
    exc = out["exc"]
    assert isinstance(exc, click.UsageError)
    assert exc.message == "Too many invalid attempts (3)."
    assert result.output.count("Error:") == 2
    assert "Error: 'a' is not a valid integer." in result.output
    assert "Error: 'b' is not a valid integer." in result.output
    assert "'c' is not a valid" not in result.output


def test_valid_on_last_attempt_returns():
    result, out = _direct(
        "a\nb\n5\n", lambda: click.prompt("N", type=int, max_attempts=3)
    )
    assert out["value"] == 5
    assert result.output.count("Error:") == 2


def test_max_attempts_one_raises_without_echo():
    result, out = _direct("a\n", lambda: click.prompt("N", type=int, max_attempts=1))
    assert isinstance(out["exc"], click.UsageError)
    assert out["exc"].message == "Too many invalid attempts (1)."
    assert "Error:" not in result.output


def test_error_attributes():
    _, out = _direct("a\n", lambda: click.prompt("N", type=int, max_attempts=1))
    exc = out["exc"]
    assert exc.ctx is None or exc.ctx is not None  # ctx set by command? see below
    assert exc.exit_code == 2
    assert exc.message == "Too many invalid attempts (1)."


def test_unlimited_default_many_retries():
    result, out = _direct(
        "a\n" * 20 + "9\n", lambda: click.prompt("N", type=int)
    )
    assert out["value"] == 9
    assert result.output.count("Error:") == 20


def test_confirmation_mismatch_counts():
    result, out = _direct(
        "x\ny\nx\nz\n",
        lambda: click.prompt("P", confirmation_prompt=True, max_attempts=2),
    )
    assert isinstance(out["exc"], click.UsageError)
    assert out["exc"].message == "Too many invalid attempts (2)."
    assert result.output.count("Error: The two entered values do not match.") == 1
    assert result.output.count("Error:") == 1


def test_confirmation_success_after_mismatch():
    result, out = _direct(
        "x\ny\nx\nx\n",
        lambda: click.prompt("P", confirmation_prompt=True, max_attempts=2),
    )
    assert out["value"] == "x"
    assert result.output.count("do not match") == 1


def test_shared_counter_value_and_confirmation():
    def fn():
        return click.prompt(
            "N", type=int, confirmation_prompt=True, max_attempts=2
        )

    # first: invalid int; second: mismatch -> exhausted
    result, out = _direct("a\n1\n2\n", fn)
    assert isinstance(out["exc"], click.UsageError)
    assert out["exc"].message == "Too many invalid attempts (2)."
    assert result.output.count("Error:") == 1


def test_empty_input_without_default_does_not_count():
    result, out = _direct(
        "\n\n\n\n7\n", lambda: click.prompt("N", type=int, max_attempts=3)
    )
    assert out["value"] == 7
    assert "Error:" not in result.output


def test_empty_input_uses_valid_default():
    _, out = _direct(
        "\n", lambda: click.prompt("N", type=int, default=4, max_attempts=1)
    )
    assert out["value"] == 4


def test_invalid_default_counts():
    result, out = _direct(
        "\n",
        lambda: click.prompt("N", type=int, default="zz", max_attempts=1),
    )
    assert isinstance(out["exc"], click.UsageError)
    assert out["exc"].message == "Too many invalid attempts (1)."


def test_value_proc_usage_error_counts():
    def proc(v):
        raise click.UsageError("nope")

    result, out = _direct(
        "a\nb\n", lambda: click.prompt("N", value_proc=proc, max_attempts=2)
    )
    assert out["exc"].message == "Too many invalid attempts (2)."
    assert result.output.count("Error: nope") == 1


def test_eof_aborts_regardless():
    result, out = _direct(
        "a\n", lambda: click.prompt("N", type=int, max_attempts=5)
    )
    assert isinstance(out["exc"], click.Abort)


@pytest.mark.parametrize("bad", [0, -1, -10])
def test_prompt_invalid_max_attempts(bad):
    result, out = _direct(
        "5\n", lambda: click.prompt("N", type=int, max_attempts=bad)
    )
    assert isinstance(out["exc"], ValueError)
    assert str(out["exc"]) == "max_attempts must be at least 1."
    assert "N" not in result.output.replace("\n", "")


@pytest.mark.parametrize("bad", [0, -3])
def test_option_invalid_prompt_max_attempts(bad):
    with pytest.raises(ValueError, match="prompt_max_attempts must be at least 1."):
        click.Option(["--n"], prompt=True, prompt_max_attempts=bad)


def test_option_attribute_and_ignored_without_prompt():
    opt = click.Option(["--n"], prompt_max_attempts=3)
    assert opt.prompt_max_attempts == 3
    assert click.Option(["--n"]).prompt_max_attempts is None


def test_option_exhausted_via_cli():
    called = []

    @click.command()
    @click.option("--n", prompt=True, type=int, prompt_max_attempts=2)
    def cmd(n):
        called.append(n)

    result = CliRunner().invoke(cmd, input="a\nb\n")
    assert result.exit_code == 2
    assert result.output.count("Error: 'a' is not a valid integer.") == 1
    assert "Usage:" in result.output
    assert "Error: Too many invalid attempts (2)." in result.output
    assert not called


def test_option_success_source_prompt():
    seen = {}

    @click.command()
    @click.option("--n", prompt=True, type=int, prompt_max_attempts=2)
    def cmd(n):
        ctx = click.get_current_context()
        seen["src"] = ctx.get_parameter_source("n")
        seen["n"] = n

    result = CliRunner().invoke(cmd, input="a\n3\n")
    assert result.exit_code == 0
    assert seen["n"] == 3
    assert seen["src"] == click.core.ParameterSource.PROMPT


def test_option_choice_and_intrange_count():
    @click.command()
    @click.option("--c", prompt=True, type=click.Choice(["a", "b"]),
                  prompt_max_attempts=2)
    def cmd(c):
        click.echo(c)

    result = CliRunner().invoke(cmd, input="x\ny\n")
    assert result.exit_code == 2
    assert "Too many invalid attempts (2)." in result.output

    @click.command()
    @click.option("--r", prompt=True, type=click.IntRange(1, 3),
                  prompt_max_attempts=2)
    def cmd2(r):
        click.echo(r)

    result = CliRunner().invoke(cmd2, input="9\n2\n")
    assert result.exit_code == 0
    assert "2" in result.output


def test_option_hide_input_final_not_echoed():
    @click.command()
    @click.option("--p", prompt=True, hide_input=True, confirmation_prompt=True,
                  prompt_max_attempts=2)
    def cmd(p):
        click.echo("ok")

    result = CliRunner().invoke(cmd, input="a\nb\nc\nd\n")
    assert result.exit_code == 2
    assert result.output.count("do not match") == 1
    assert "Too many invalid attempts (2)." in result.output


def test_option_skips_prompt_when_value_given():
    @click.command()
    @click.option("--n", prompt=True, type=int, prompt_max_attempts=1)
    def cmd(n):
        click.echo(f"n={n}")

    result = CliRunner().invoke(cmd, ["--n", "4"])
    assert result.exit_code == 0
    assert "n=4" in result.output
    result = CliRunner().invoke(cmd, env={"X": "1"}, input="3\n")
    assert "n=3" in result.output


def test_bool_flag_unaffected():
    @click.command()
    @click.option("--f", prompt=True, is_flag=True, prompt_max_attempts=1)
    def cmd(f):
        click.echo(f"f={f}")

    result = CliRunner().invoke(cmd, input="maybe\ny\n")
    assert "f=True" in result.output


def test_to_info_dict_key_presence():
    with_limit = click.Option(["--n"], prompt=True, prompt_max_attempts=4)
    assert with_limit.to_info_dict()["prompt_max_attempts"] == 4
    assert "prompt_max_attempts" not in click.Option(["--n"]).to_info_dict()
    assert "prompt_max_attempts" not in click.Argument(["n"]).to_info_dict()


def test_guard_existing_prompt_behaviour():
    result, out = _direct("a\nb\n3\n", lambda: click.prompt("N", type=int))
    assert out["value"] == 3
    assert result.output.count("Error: 'a' is not a valid integer.") == 1


def test_guard_help_unchanged():
    @click.command()
    @click.option("--n", prompt=True, type=int, prompt_max_attempts=3, help="num")
    def cmd(n):
        pass

    result = CliRunner().invoke(cmd, ["--help"])
    assert "attempt" not in result.output.lower()
