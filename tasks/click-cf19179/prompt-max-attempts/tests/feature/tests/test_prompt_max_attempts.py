import click
import pytest
from click.testing import CliRunner


def _proc(s):
    if s != "ok":
        raise click.UsageError("bad")
    return s


def _run_prompt(input_text, **kwargs):
    """Run click.prompt in a CliRunner and return (result_value, exception, output)."""
    runner = CliRunner()
    box = {}

    @click.command()
    def cmd():
        try:
            box["value"] = click.prompt("X", **kwargs)
        except BaseException as e:  # noqa: BLE001
            box["exc"] = e

    result = runner.invoke(cmd, input=input_text)
    return box.get("value"), box.get("exc"), result.output


def test_success_before_cap():
    value, exc, out = _run_prompt("a\nb\nok\n", value_proc=_proc, max_attempts=3)
    assert exc is None
    assert value == "ok"
    assert out.count("Error: bad") == 2


def test_cap_reached_raises_usage_error():
    value, exc, out = _run_prompt("a\nb\nc\n", value_proc=_proc, max_attempts=3)
    assert isinstance(exc, click.UsageError)
    assert exc.message == "Too many invalid attempts (3)."
    assert exc.ctx is None
    assert exc.exit_code == 2
    assert out.count("Error: bad") == 2


def test_cap_one_echoes_nothing():
    value, exc, out = _run_prompt("a\n", value_proc=_proc, max_attempts=1)
    assert isinstance(exc, click.UsageError)
    assert exc.message == "Too many invalid attempts (1)."
    assert "Error:" not in out


def test_empty_input_not_counted():
    value, exc, out = _run_prompt("\n\na\nok\n", value_proc=_proc, max_attempts=3)
    assert exc is None
    assert value == "ok"
    assert out.count("Error: bad") == 1


def test_default_fallback_not_counted():
    value, exc, out = _run_prompt(
        "\n", default="ok", value_proc=_proc, max_attempts=1
    )
    assert exc is None
    assert value == "ok"


def test_invalid_default_counts():
    value, exc, out = _run_prompt(
        "\n", default="nope", value_proc=_proc, max_attempts=1
    )
    assert isinstance(exc, click.UsageError)
    assert exc.message == "Too many invalid attempts (1)."


def test_confirmation_mismatch_cap():
    value, exc, out = _run_prompt(
        "ok\nx\nok\ny\n", confirmation_prompt=True, value_proc=_proc, max_attempts=2
    )
    assert isinstance(exc, click.UsageError)
    assert exc.message == "Too many invalid attempts (2)."
    assert out.count("Error: The two entered values do not match.") == 1


def test_confirmation_second_pair_ok():
    value, exc, out = _run_prompt(
        "ok\nx\nok\nok\n", confirmation_prompt=True, value_proc=_proc, max_attempts=2
    )
    assert exc is None
    assert value == "ok"
    assert out.count("Error: The two entered values do not match.") == 1


def test_shared_counter():
    value, exc, out = _run_prompt(
        "bad\nok\nx\nok\nok\n",
        confirmation_prompt=True,
        value_proc=_proc,
        max_attempts=3,
    )
    assert exc is None
    assert value == "ok"
    assert "Error: bad" in out
    assert out.count("do not match") == 1


def test_shared_counter_hits_cap():
    value, exc, out = _run_prompt(
        "bad\nok\nx\nok\ny\n",
        confirmation_prompt=True,
        value_proc=_proc,
        max_attempts=3,
    )
    assert isinstance(exc, click.UsageError)
    assert exc.message == "Too many invalid attempts (3)."


@pytest.mark.parametrize("bad", [0, -1, -5])
def test_prompt_invalid_max_attempts(bad):
    value, exc, out = _run_prompt("ok\n", max_attempts=bad)
    assert isinstance(exc, ValueError)
    assert str(exc) == "max_attempts must be at least 1."
    assert out == ""


@pytest.mark.parametrize("bad", [0, -2])
def test_option_invalid_prompt_max_attempts(bad):
    with pytest.raises(ValueError, match="max_attempts must be at least 1."):
        click.Option(["--x"], prompt_max_attempts=bad)


def test_non_usage_error_propagates():
    def proc(s):
        raise ValueError("boom")

    value, exc, out = _run_prompt("a\nb\n", value_proc=proc, max_attempts=1)
    assert isinstance(exc, ValueError)
    assert str(exc) == "boom"


def test_eof_aborts():
    value, exc, out = _run_prompt("a\n", value_proc=_proc, max_attempts=5)
    assert isinstance(exc, click.Abort)


def test_eof_in_confirmation_aborts():
    value, exc, out = _run_prompt(
        "ok\n", confirmation_prompt=True, max_attempts=5
    )
    assert isinstance(exc, click.Abort)


def test_none_retries_forever():
    inp = "a\n" * 30 + "ok\n"
    value, exc, out = _run_prompt(inp, value_proc=_proc)
    assert exc is None
    assert value == "ok"
    assert out.count("Error: bad") == 30


def test_counter_per_call():
    runner = CliRunner()
    box = []

    @click.command()
    def cmd():
        for _ in range(2):
            try:
                click.prompt("X", value_proc=_proc, max_attempts=2)
            except click.UsageError as e:
                box.append(e.message)

    runner.invoke(cmd, input="a\nb\na\nb\n")
    assert box == ["Too many invalid attempts (2)."] * 2


def test_err_true_intermediate_to_stderr():
    runner = CliRunner()

    @click.command()
    def cmd():
        try:
            click.prompt("X", value_proc=_proc, max_attempts=2, err=True)
        except click.UsageError:
            pass

    result = runner.invoke(cmd, input="a\nb\n")
    assert "Error: bad" in result.stderr
    assert "Error: bad" not in result.stdout
    assert "Too many" not in result.stderr


def test_hide_input_message_has_no_input():
    value, exc, out = _run_prompt(
        "secret1\nsecret2\n", value_proc=_proc, max_attempts=2, hide_input=True
    )
    assert isinstance(exc, click.UsageError)
    assert "secret" not in exc.message


def test_option_standalone_exit_code():
    @click.command()
    @click.option("--n", type=int, prompt=True, prompt_max_attempts=2)
    def cmd(n):
        click.echo(n)

    result = CliRunner().invoke(cmd, input="a\nb\n")
    assert result.exit_code == 2
    assert "Error: Too many invalid attempts (2)." in result.stderr
    assert "Usage:" in result.stderr
    assert "Try 'cmd --help' for help." in result.stderr
    assert "Invalid value for" not in result.stderr
    assert result.stdout.count("Error: 'a' is not a valid integer.") == 1


def test_option_non_standalone():
    @click.command()
    @click.option("--n", type=int, prompt=True, prompt_max_attempts=2)
    def cmd(n):
        click.echo(n)

    result = CliRunner().invoke(cmd, input="a\nb\n", standalone_mode=False)
    assert isinstance(result.exception, click.UsageError)
    assert result.exception.message == "Too many invalid attempts (2)."


def test_option_success():
    @click.command()
    @click.option("--n", type=int, prompt=True, prompt_max_attempts=2)
    def cmd(n):
        click.echo(n)

    result = CliRunner().invoke(cmd, input="a\n5\n")
    assert result.exit_code == 0
    assert "5" in result.stdout


def test_option_cmdline_value_no_prompt():
    @click.command()
    @click.option("--n", type=int, prompt=True, prompt_max_attempts=1)
    def cmd(n):
        click.echo(n)

    result = CliRunner().invoke(cmd, ["--n", "x"])
    assert result.exit_code == 2
    assert "Too many" not in result.stderr
    assert "Invalid value for" in result.stderr


def test_option_without_prompt_stores_attr():
    opt = click.Option(["--x"], prompt_max_attempts=4)
    assert opt.prompt_max_attempts == 4
    assert click.Option(["--y"]).prompt_max_attempts is None


def test_to_info_dict_key():
    assert click.Option(["--x"]).to_info_dict()["prompt_max_attempts"] is None
    assert (
        click.Option(["--x"], prompt_max_attempts=3).to_info_dict()[
            "prompt_max_attempts"
        ]
        == 3
    )


def test_help_option_info_dict_has_key():
    @click.command()
    def cmd():
        pass

    ctx = click.Context(cmd)
    params = cmd.to_info_dict(ctx)["params"]
    assert params
    assert all("prompt_max_attempts" in p for p in params)


def test_help_unchanged():
    @click.command()
    @click.option("--n", prompt=True, prompt_max_attempts=3, help="num")
    def cmd(n):
        pass

    result = CliRunner().invoke(cmd, ["--help"])
    assert "max_attempts" not in result.output
    assert "num" in result.output


def test_existing_prompt_behaviour_guard():
    value, exc, out = _run_prompt("a\nb\nok\n", value_proc=_proc)
    assert exc is None and value == "ok"
    assert out.count("Error: bad") == 2
