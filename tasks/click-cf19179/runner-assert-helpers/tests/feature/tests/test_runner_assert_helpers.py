import pytest

import click
from click.testing import CliRunner


def _runner():
    return CliRunner()


def _ok_cli():
    @click.command()
    @click.option("--name", default="world")
    def cli(name):
        click.echo(f"Hello {name}")
        click.echo("warn", err=True)

    return cli


def _exit_cli(code):
    @click.command()
    def cli():
        click.echo("bye")
        raise SystemExit(code)

    return cli


def _raise_cli(exc):
    @click.command()
    def cli():
        click.echo("before")
        raise exc

    return cli


def _message(excinfo):
    return str(excinfo.value)


def test_success_returns_self():
    result = _runner().invoke(_ok_cli(), [])
    assert result.assert_success() is result


def test_success_fails_with_exit_code():
    result = _runner().invoke(_exit_cli(3), [])
    with pytest.raises(AssertionError) as e:
        result.assert_success()
    msg = _message(e)
    lines = msg.split("\n")
    assert lines[0] == "Expected exit code 0, got 3."
    assert lines[1] == "exit code: 3"
    assert lines[2].startswith("exception: SystemExit(")
    assert lines[3] == "output:"
    assert msg.endswith("\nbye\n")


def test_exit_code_pass_and_chain():
    result = _runner().invoke(_exit_cli(3), [])
    assert result.assert_exit_code(3) is result
    assert result.assert_exit_code(code=3).assert_exit_code(3) is result


def test_exit_code_mismatch_message_exact():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError) as e:
        result.assert_exit_code(2)
    assert _message(e) == (
        "Expected exit code 2, got 0.\n"
        "exit code: 0\n"
        "exception: None\n"
        "output:\n"
        "Hello world\nwarn\n"
    )


def test_exit_code_no_coercion():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError):
        result.assert_exit_code(1)
    with pytest.raises(AssertionError):
        result.assert_exit_code(256)


@pytest.mark.parametrize("stream", ["output", "stdout", "stderr"])
def test_output_contains_streams(stream):
    result = _runner().invoke(_ok_cli(), ["--name", "x"])
    expected = {"output": "Hello x", "stdout": "Hello x", "stderr": "warn"}[stream]
    assert result.assert_output_contains(expected, stream=stream) is result
    assert result.assert_output_contains(expected, stream) is result


def test_output_contains_default_is_output_mixed():
    result = _runner().invoke(_ok_cli(), [])
    result.assert_output_contains("Hello").assert_output_contains("warn")


def test_stdout_does_not_contain_stderr_text():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError) as e:
        result.assert_output_contains("warn", stream="stdout")
    assert _message(e).split("\n")[0] == "Expected stdout to contain 'warn'."
    with pytest.raises(AssertionError) as e:
        result.assert_output_contains("Hello", stream="stderr")
    assert _message(e).split("\n")[0] == "Expected stderr to contain 'Hello'."


def test_output_contains_message_full_layout():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError) as e:
        result.assert_output_contains("boom", stream="stderr")
    assert _message(e) == (
        "Expected stderr to contain 'boom'.\n"
        "exit code: 0\n"
        "exception: None\n"
        "output:\n"
        "Hello world\nwarn\n"
    )


def test_output_contains_case_sensitive_and_empty():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError):
        result.assert_output_contains("hello")
    assert result.assert_output_contains("") is result
    assert result.assert_output_contains("", stream="stderr") is result


def test_output_contains_newline_normalised():
    @click.command()
    def cli():
        click.echo("a\r\nb", nl=False)

    result = _runner().invoke(cli, [])
    result.assert_output_contains("a\nb")


@pytest.mark.parametrize("stream", ["foo", "OUTPUT", "", "out"])
def test_invalid_stream_raises_value_error(stream):
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(ValueError) as e:
        result.assert_output_contains("Hello", stream=stream)
    assert str(e.value) == (
        f"Invalid stream {stream!r}. Choose from 'output', 'stdout' or 'stderr'."
    )


def test_invalid_stream_even_when_failed_exit():
    result = _runner().invoke(_exit_cli(5), [])
    with pytest.raises(ValueError):
        result.assert_output_contains("", stream="foo")


def test_failed_with_pass_and_hierarchy():
    result = _runner().invoke(_raise_cli(ValueError("bad")), [])
    assert result.exit_code == 1
    assert result.assert_failed_with(ValueError) is result
    result.assert_failed_with(Exception)
    result.assert_failed_with((KeyError, ValueError))
    result.assert_exit_code(1)


def test_failed_with_keyword():
    result = _runner().invoke(_raise_cli(ValueError("bad")), [])
    assert result.assert_failed_with(exception_type=ValueError) is result


def test_failed_with_different_exception_message():
    result = _runner().invoke(_raise_cli(ValueError("bad")), [])
    with pytest.raises(AssertionError) as e:
        result.assert_failed_with(KeyError)
    msg = _message(e)
    assert msg.split("\n")[0] == "Expected an exception of type KeyError, got ValueError."
    assert msg.split("\n")[1] == "exit code: 1"
    assert msg.split("\n")[2] == f"exception: {result.exception!r}"
    assert msg.endswith("output:\nbefore\n")


@pytest.mark.parametrize(
    "raised,expected",
    [
        (ValueError("a"), "KeyError"),
        (KeyError("a"), "ValueError"),
        (RuntimeError("a"), "OSError"),
        (ValueError("a"), "TypeError"),
    ],
)
def test_failed_with_mismatch_raises(raised, expected):
    result = _runner().invoke(_raise_cli(raised), [])
    target = {
        "KeyError": KeyError,
        "ValueError": ValueError,
        "OSError": OSError,
        "TypeError": TypeError,
    }[expected]
    with pytest.raises(AssertionError) as e:
        result.assert_failed_with(target)
    assert _message(e).split("\n")[0] == (
        f"Expected an exception of type {expected}, got {type(raised).__name__}."
    )


def test_failed_with_tuple_mismatch_does_not_pass():
    result = _runner().invoke(_raise_cli(RuntimeError("x")), [])
    with pytest.raises(AssertionError):
        result.assert_failed_with((ValueError, KeyError, OSError))


def test_failed_with_sibling_not_matching():
    result = _runner().invoke(_raise_cli(KeyError("x")), [])
    with pytest.raises(AssertionError):
        result.assert_failed_with(IndexError)
    result.assert_failed_with(LookupError)


def test_failed_with_tuple_name_join():
    result = _runner().invoke(_raise_cli(RuntimeError("x")), [])
    with pytest.raises(AssertionError) as e:
        result.assert_failed_with((ValueError, KeyError))
    assert _message(e).split("\n")[0] == (
        "Expected an exception of type ValueError or KeyError, got RuntimeError."
    )


def test_failed_with_no_exception():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError) as e:
        result.assert_failed_with(ValueError)
    assert _message(e) == (
        "Expected an exception of type ValueError, but none was raised.\n"
        "exit code: 0\n"
        "exception: None\n"
        "output:\n"
        "Hello world\nwarn\n"
    )


def test_failed_with_no_exception_tuple_name():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError) as e:
        result.assert_failed_with((ValueError, KeyError))
    assert _message(e).split("\n")[0] == (
        "Expected an exception of type ValueError or KeyError, but none was raised."
    )


def test_failed_with_systemexit_not_counted():
    result = _runner().invoke(_exit_cli(3), [])
    result.assert_exit_code(3)
    for t in (SystemExit, Exception, BaseException):
        with pytest.raises(AssertionError) as e:
            result.assert_failed_with(t)
        assert _message(e).split("\n")[0] == (
            f"Expected an exception of type {t.__name__}, but none was raised."
        )


def test_failed_with_usage_error_is_systemexit():
    result = _runner().invoke(_ok_cli(), ["--bogus"])
    assert result.exit_code == 2
    with pytest.raises(AssertionError) as e:
        result.assert_failed_with(click.UsageError)
    assert "but none was raised." in _message(e).split("\n")[0]


def test_failed_with_invalid_type_is_type_error():
    result = _runner().invoke(_raise_cli(ValueError("bad")), [])
    with pytest.raises(TypeError):
        result.assert_failed_with("ValueError")


def test_success_failure_shows_exception_repr():
    result = _runner().invoke(_raise_cli(ValueError("bad")), [])
    with pytest.raises(AssertionError) as e:
        result.assert_success()
    assert f"exception: {result.exception!r}" in _message(e).split("\n")
    assert "exception: ValueError(" in _message(e)


def test_chain_stops_at_first_failure():
    result = _runner().invoke(_ok_cli(), [])
    with pytest.raises(AssertionError) as e:
        result.assert_success().assert_exit_code(4).assert_output_contains("zzz")
    assert _message(e).startswith("Expected exit code 4, got 0.")


def test_assertions_do_not_modify_result():
    result = _runner().invoke(_ok_cli(), [])
    before = (result.exit_code, result.output, result.stdout, result.stderr,
              result.exception)
    result.assert_success().assert_exit_code(0).assert_output_contains("Hello")
    after = (result.exit_code, result.output, result.stdout, result.stderr,
             result.exception)
    assert before == after


def test_existing_behaviour_unchanged():
    result = _runner().invoke(_ok_cli(), ["--name", "z"])
    assert result.exit_code == 0
    assert result.stdout == "Hello z\n"
    assert result.stderr == "warn\n"
    assert result.output == "Hello z\nwarn\n"
    assert result.exception is None
    assert repr(result) == "<Result okay>"
