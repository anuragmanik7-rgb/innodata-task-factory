import click
import pytest
from click.testing import CliRunner


def _ctx():
    return click.Context(click.Command("x"))


def test_registration_returns_same_object():
    ctx = _ctx()

    def f(exc):
        pass

    def g():
        pass

    assert ctx.call_on_error(f) is f
    assert ctx.call_on_success(g) is g


def test_exit_exception_initially_none():
    assert _ctx().exit_exception is None


def test_success_hooks_run_reverse_order_on_with():
    log = []
    ctx = _ctx()
    ctx.call_on_success(lambda: log.append("a"))
    ctx.call_on_success(lambda: log.append("b"))
    ctx.call_on_error(lambda e: log.append("err"))
    with ctx:
        pass
    assert log == ["b", "a"]


def test_error_hooks_run_reverse_order_with_exception():
    log = []
    ctx = _ctx()
    err = RuntimeError("boom")
    ctx.call_on_error(lambda e: log.append(("a", e)))
    ctx.call_on_error(lambda e: log.append(("b", e)))
    ctx.call_on_success(lambda: log.append("ok"))
    with pytest.raises(RuntimeError):
        with ctx:
            raise err
    assert log == [("b", err), ("a", err)]
    assert log[0][1] is err


def test_close_is_success():
    log = []
    ctx = _ctx()
    ctx.call_on_success(lambda: log.append("ok"))
    ctx.call_on_error(lambda e: log.append("err"))
    ctx.close()
    assert log == ["ok"]


def test_hooks_before_close_callbacks():
    log = []
    ctx = _ctx()
    ctx.call_on_close(lambda: log.append("close1"))
    ctx.call_on_success(lambda: log.append("ok"))
    ctx.call_on_close(lambda: log.append("close2"))
    ctx.close()
    assert log == ["ok", "close2", "close1"]


def test_cli_example_order():
    log = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.call_on_close(lambda: log.append("close"))
        ctx.call_on_success(lambda: log.append("ok1"))
        ctx.call_on_success(lambda: log.append("ok2"))
        ctx.call_on_error(lambda e: log.append("err"))

    CliRunner().invoke(cli, [])
    assert log == ["ok2", "ok1", "close"]


@pytest.mark.parametrize("kind", ["usage", "runtime"])
def test_cli_error_hooks(kind):
    log = []
    exc = (
        click.UsageError("x") if kind == "usage" else RuntimeError("boom")
    )

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.call_on_close(lambda: log.append("close"))
        ctx.call_on_success(lambda: log.append("ok"))
        ctx.call_on_error(lambda e: log.append(e))
        raise exc

    result = CliRunner().invoke(cli, [])
    assert len(log) == 2 and log[0] is exc and log[1] == "close"
    assert result.exit_code == (2 if kind == "usage" else 1)


def test_exit_zero_is_success():
    log = []
    ctx = _ctx()
    ctx.call_on_success(lambda: log.append("ok"))
    ctx.call_on_error(lambda e: log.append("err"))
    with pytest.raises(click.exceptions.Exit):
        with ctx:
            raise click.exceptions.Exit(0)
    assert log == ["ok"]
    assert ctx.exit_exception is None


def test_ctx_exit_nonzero_runs_error_once():
    log = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.call_on_error(lambda e: log.append((type(e).__name__, e.exit_code)))
        ctx.call_on_success(lambda: log.append("ok"))
        ctx.exit(1)

    result = CliRunner().invoke(cli, [])
    assert log == [("Exit", 1)]
    assert result.exit_code == 1


def test_ctx_exit_zero_runs_success_once():
    log = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.call_on_success(lambda: log.append("ok"))
        ctx.call_on_error(lambda e: log.append("err"))
        ctx.exit()

    result = CliRunner().invoke(cli, [])
    assert log == ["ok"]
    assert result.exit_code == 0


def test_exit_stack_gets_no_exc_on_ctx_exit_and_error_hook_gets_exit():
    ctx = _ctx()
    seen = []
    ctx.call_on_error(lambda e: seen.append(e))
    with pytest.raises(click.exceptions.Exit) as ei:
        ctx.exit(3)
    assert seen == [ei.value]
    assert ei.value.exit_code == 3


def test_exit_exception_during_teardown_and_reset():
    ctx = _ctx()
    seen = []
    err = ValueError("v")
    ctx.call_on_error(lambda e: seen.append(("hook", ctx.exit_exception)))
    ctx.call_on_close(lambda: seen.append(("close", ctx.exit_exception)))
    with pytest.raises(ValueError):
        with ctx:
            raise err
    assert seen == [("hook", err), ("close", err)]
    assert ctx.exit_exception is None


def test_exit_exception_none_on_success_during_teardown():
    ctx = _ctx()
    seen = []
    ctx.call_on_success(lambda: seen.append(ctx.exit_exception))
    ctx.call_on_close(lambda: seen.append(ctx.exit_exception))
    ctx.close()
    assert seen == [None, None]


def test_hook_exception_propagates_skips_rest_and_close_runs():
    log = []
    ctx = _ctx()
    ctx.call_on_close(lambda: log.append("close"))
    ctx.call_on_success(lambda: log.append("first"))

    def bad():
        raise KeyError("bad")

    ctx.call_on_success(bad)
    with pytest.raises(KeyError):
        ctx.close()
    assert log == ["close"]
    assert ctx.exit_exception is None


def test_hook_exception_not_suppressed_by_resource():
    import contextlib

    ctx = _ctx()
    ctx.with_resource(contextlib.suppress(Exception))

    def bad():
        raise KeyError("bad")

    ctx.call_on_success(bad)
    with pytest.raises(KeyError):
        ctx.close()


def test_classification_ignores_suppressing_resource():
    import contextlib

    log = []
    ctx = _ctx()
    ctx.with_resource(contextlib.suppress(RuntimeError))
    ctx.call_on_error(lambda e: log.append("err"))
    ctx.call_on_success(lambda: log.append("ok"))
    with ctx:
        raise RuntimeError("x")
    assert log == ["err"]


def test_nested_contexts_child_first():
    log = []

    @click.group()
    @click.pass_context
    def grp(ctx):
        ctx.call_on_error(lambda e: log.append("parent"))

    @grp.command()
    @click.pass_context
    def sub(ctx):
        ctx.call_on_error(lambda e: log.append("child"))
        raise RuntimeError("x")

    result = CliRunner().invoke(grp, ["sub"])
    assert log == ["child", "parent"]
    assert isinstance(result.exception, RuntimeError)


def test_group_success_runs_both():
    log = []

    @click.group()
    @click.pass_context
    def grp(ctx):
        ctx.call_on_success(lambda: log.append("parent"))

    @grp.command()
    @click.pass_context
    def sub(ctx):
        ctx.call_on_success(lambda: log.append("child"))

    CliRunner().invoke(grp, ["sub"])
    assert log == ["child", "parent"]


def test_chained_second_fails():
    log = []

    @click.group(chain=True)
    def grp():
        pass

    @grp.command()
    @click.pass_context
    def a(ctx):
        ctx.call_on_success(lambda: log.append("a-ok"))
        ctx.call_on_error(lambda e: log.append("a-err"))

    @grp.command()
    @click.pass_context
    def b(ctx):
        ctx.call_on_success(lambda: log.append("b-ok"))
        ctx.call_on_error(lambda e: log.append("b-err"))
        raise RuntimeError("x")

    CliRunner().invoke(grp, ["a", "b"])
    assert log == ["a-ok", "b-err"]


def test_nested_with_only_outer_runs():
    log = []
    ctx = _ctx()
    ctx.call_on_error(lambda e: log.append("err"))
    ctx.call_on_success(lambda: log.append("ok"))
    with ctx:
        with pytest.raises(RuntimeError):
            with ctx:
                raise RuntimeError("x")
        assert log == []
    assert log == ["ok"]


def test_scope_cleanup_false_runs_nothing_then_later():
    log = []
    ctx = _ctx()
    ctx.call_on_error(lambda e: log.append("err"))
    ctx.call_on_success(lambda: log.append("ok"))
    with pytest.raises(RuntimeError):
        with ctx.scope(cleanup=False):
            raise RuntimeError("x")
    assert log == []
    ctx.close()
    assert log == ["ok"]


def test_scope_cleanup_true_runs_hooks():
    log = []
    ctx = _ctx()
    ctx.call_on_success(lambda: log.append("ok"))
    with ctx.scope():
        pass
    assert log == ["ok"]


def test_abort_and_keyboard_interrupt_are_errors():
    for exc in (click.Abort(), KeyboardInterrupt()):
        log = []
        ctx = _ctx()
        ctx.call_on_error(lambda e: log.append(e))
        with pytest.raises(type(exc)):
            with ctx:
                raise exc
        assert log == [exc]


def test_abort_output_unchanged():
    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.abort()

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 1
    assert "Aborted!" in result.output


def test_hooks_consumed_after_teardown():
    log = []
    ctx = _ctx()
    ctx.call_on_success(lambda: log.append("ok"))
    ctx.close()
    ctx.close()
    assert log == ["ok"]


def test_same_function_twice_runs_twice():
    log = []
    ctx = _ctx()

    def f():
        log.append(1)

    ctx.call_on_success(f)
    ctx.call_on_success(f)
    ctx.close()
    assert log == [1, 1]


def test_hook_registered_during_teardown_runs_next_time():
    log = []
    ctx = _ctx()

    def late():
        log.append("late")

    def first():
        log.append("first")
        ctx.call_on_success(late)

    ctx.call_on_success(first)
    ctx.close()
    assert log == ["first"]
    ctx.close()
    assert log == ["first", "late"]


def test_wrong_arity_raises_typeerror():
    ctx = _ctx()
    ctx.call_on_error(lambda: None)
    with pytest.raises(TypeError):
        with ctx:
            raise RuntimeError("x")


def test_non_callable_accepted_then_typeerror():
    ctx = _ctx()
    ctx.call_on_success(5)
    with pytest.raises(TypeError):
        ctx.close()


def test_guard_call_on_close_and_exit_code():
    log = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.call_on_close(lambda: log.append("c"))
        ctx.exit(4)

    result = CliRunner().invoke(cli, [])
    assert log == ["c"]
    assert result.exit_code == 4
