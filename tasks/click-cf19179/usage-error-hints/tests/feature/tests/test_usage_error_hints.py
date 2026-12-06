import errno

import pytest

import click
from click.testing import CliRunner


def make_runner():
    return CliRunner()


def make_cmd(error_map, exc, **kwargs):
    @click.command(error_map=error_map, **kwargs)
    def cli():
        raise exc

    return cli


def run(cmd, args=None, **kw):
    return CliRunner().invoke(cmd, args or [], **kw)


def test_error_handlers_default_empty():
    cmd = click.Command("x")
    assert cmd.error_handlers == {}
    assert click.Command("x", error_map={}).error_handlers == {}
    assert click.Command("x", error_map=None).error_handlers == {}


def test_error_handlers_is_copy_and_ordered():
    m = {ValueError: (1, None), KeyError: (2, "x")}
    cmd = click.Command("x", error_map=m)
    m[OSError] = (3, None)
    assert cmd.error_handlers == {ValueError: (1, None), KeyError: (2, "x")}


def test_message_none_uses_str_exc():
    cmd = make_cmd({FileNotFoundError: (3, None)}, FileNotFoundError("no such file: x.txt"))
    r = run(cmd)
    assert r.exit_code == 3
    assert r.stderr == "Error: no such file: x.txt\n"
    assert r.stdout == ""
    assert isinstance(r.exception, SystemExit)


def test_message_placeholder():
    cmd = make_cmd({ValueError: (4, "bad value ({exc})")}, ValueError("nope"))
    r = run(cmd)
    assert r.exit_code == 4
    assert r.stderr == "Error: bad value (nope)\n"


def test_message_without_placeholder():
    cmd = make_cmd({KeyError: (5, "failed")}, KeyError("k"))
    r = run(cmd)
    assert r.exit_code == 5
    assert r.stderr == "Error: failed\n"


def test_other_braces_untouched_and_multiple_placeholders():
    cmd = make_cmd({ValueError: (2, "{a} { {exc}-{exc} }")}, ValueError("z"))
    r = run(cmd)
    assert r.stderr == "Error: {a} { z-z }\n"


@pytest.mark.parametrize(
    ("exc", "code"),
    [(FileNotFoundError("a"), 3), (PermissionError("a"), 7)],
)
def test_most_specific_wins_regardless_of_order(exc, code):
    for m in (
        {OSError: (7, None), FileNotFoundError: (3, None)},
        {FileNotFoundError: (3, None), OSError: (7, None)},
    ):
        assert run(make_cmd(m, exc)).exit_code == code


@pytest.mark.parametrize("exc", [FileNotFoundError("a"), PermissionError("a")])
def test_base_exception_key(exc):
    r = run(make_cmd({Exception: (9, "x")}, exc))
    assert r.exit_code == 9
    assert r.stderr == "Error: x\n"


def test_exit_code_zero_and_large():
    r = run(make_cmd({ValueError: (5, "m")}, ValueError("a")))
    assert r.exit_code == 5
    assert r.stderr == "Error: m\n"


def test_unmatched_propagates_unchanged():
    err = KeyError("k")
    cmd = make_cmd({ValueError: (1, None)}, err)
    r = run(cmd)
    assert r.exception is err
    assert r.exit_code == 1
    assert r.stderr == ""


def test_non_standalone_reraises():
    err = ValueError("v")
    cmd = make_cmd({ValueError: (4, None)}, err)
    with pytest.raises(ValueError) as ei:
        cmd.main([], standalone_mode=False)
    assert ei.value is err
    r = run(cmd, standalone_mode=False)
    assert r.exception is err
    assert r.stderr == ""


@pytest.mark.parametrize(
    "exc",
    [click.ClickException("boom"), click.UsageError("u"), click.Abort(), KeyboardInterrupt(), EOFError()],
)
def test_never_intercepted(exc):
    keys = {Exception: (9, "mapped")}
    if isinstance(exc, Exception):
        keys[type(exc)] = (9, "mapped")
    plain = run(make_cmd(None, exc))
    mapped = run(make_cmd(keys, exc))
    assert mapped.exit_code == plain.exit_code
    assert mapped.stderr == plain.stderr
    assert "mapped" not in mapped.stderr


def test_exit_not_intercepted():
    @click.command(error_map={Exception: (9, "m")})
    def cli():
        click.get_current_context().exit(5)

    r = run(cli)
    assert r.exit_code == 5
    assert r.stderr == ""


def test_epipe_not_intercepted():
    err = OSError(errno.EPIPE, "pipe")
    base = run(make_cmd(None, err))
    for m in ({OSError: (9, "m")}, {Exception: (9, "m")}):
        r = run(make_cmd(m, err))
        assert r.exit_code == base.exit_code
        assert type(r.exception) is type(base.exception)
        assert r.stderr == base.stderr


def test_non_epipe_oserror_unmapped_propagates():
    err = OSError(errno.ENOENT, "nofile")
    for m in ({ValueError: (9, "m")}, None):
        r = run(make_cmd(m, err))
        assert r.exception is err
        assert r.exit_code == 1


@pytest.mark.parametrize(
    ("key", "value", "msg"),
    [
        (5, (1, None), "error_map keys must be exception classes, got 5."),
        (int, (1, None), "error_map keys must be exception classes, got <class 'int'>."),
        (ValueError, [1, None], "error_map values must be (exit_code, message) tuples, got [1, None] for ValueError."),
        (ValueError, (1,), "error_map values must be (exit_code, message) tuples, got (1,) for ValueError."),
        (ValueError, ("1", None), "error_map exit code for ValueError must be an int, got '1'."),
        (ValueError, (True, None), "error_map exit code for ValueError must be an int, got True."),
        (ValueError, (1, 2), "error_map message for ValueError must be a str or None, got 2."),
    ],
)
def test_validation_errors(key, value, msg):
    with pytest.raises(TypeError):
        click.Command("x", error_map={key: value})


def test_forwarding_group_and_decorators():
    @click.group(error_map={ValueError: (4, None)})
    def g():
        pass

    assert g.error_handlers == {ValueError: (4, None)}

    @g.command(error_map={KeyError: (6, None)})
    def sub():
        pass

    @g.group(error_map={OSError: (8, None)})
    def sub2():
        pass

    assert sub.error_handlers == {KeyError: (6, None)}
    assert sub2.error_handlers == {OSError: (8, None)}
    col = click.CommandCollection(sources=[g], error_map={KeyError: (1, None)})
    assert col.error_handlers == {KeyError: (1, None)}


def test_group_map_applies_to_subcommand():
    @click.group(error_map={ValueError: (4, None)})
    def g():
        pass

    @g.command()
    def sub():
        raise ValueError("a")

    r = run(g, ["sub"])
    assert r.exit_code == 4
    assert r.stderr == "Error: a\n"


def test_subcommand_map_replaces_group_map():
    err = ValueError("a")

    @click.group(error_map={ValueError: (4, None)})
    def g():
        pass

    @g.command(error_map={KeyError: (6, None)})
    def sub():
        raise err

    r = run(g, ["sub"])
    assert r.exception is err


def test_subcommand_entry_wins_over_group_same_class():
    @click.group(error_map={ValueError: (4, None)})
    def g():
        pass

    @g.command(error_map={ValueError: (6, "sub")})
    def sub():
        raise ValueError("a")

    r = run(g, ["sub"])
    assert r.exit_code == 6
    assert r.stderr == "Error: sub\n"


def test_group_callback_uses_group_registry_not_sub():
    @click.group(error_map={ValueError: (4, None)})
    def g():
        raise ValueError("g")

    @g.command(error_map={ValueError: (6, None)})
    def sub():
        pass

    assert run(g, ["sub"]).exit_code == 4


def test_result_callback_uses_group_registry():
    @click.group(error_map={ValueError: (4, "rc")}, chain=True)
    def g():
        pass

    @g.result_callback()
    def rc(result):
        raise ValueError("x")

    @g.command(error_map={ValueError: (6, None)})
    def sub():
        pass

    r = run(g, ["sub"])
    assert r.exit_code == 4
    assert r.stderr == "Error: rc\n"


def test_result_callback_non_chain_uses_group_registry():
    @click.group(error_map={ValueError: (4, "rc")})
    def g():
        pass

    @g.result_callback()
    def rc(result):
        raise ValueError("x")

    @g.command(error_map={ValueError: (6, None)})
    def sub():
        pass

    r = run(g, ["sub"])
    assert r.exit_code == 4
    assert r.stderr == "Error: rc\n"


def test_nested_group_result_callback_uses_inner_group_registry():
    @click.group(error_map={ValueError: (4, None)})
    def top():
        pass

    @top.group(error_map={ValueError: (5, None)})
    def mid():
        pass

    @mid.result_callback()
    def rc(result):
        raise ValueError("x")

    @mid.command(error_map={ValueError: (6, None)})
    def leaf():
        pass

    assert run(top, ["mid", "leaf"]).exit_code == 5


def test_top_result_callback_after_nested_group_uses_top_registry():
    @click.group(error_map={ValueError: (4, None)})
    def top():
        pass

    @top.result_callback()
    def rc(result):
        raise ValueError("x")

    @top.group(error_map={ValueError: (5, None)})
    def mid():
        pass

    @mid.command(error_map={ValueError: (6, None)})
    def leaf():
        pass

    assert run(top, ["mid", "leaf"]).exit_code == 4


def test_top_level_param_callback_uses_own_registry():
    def cb(ctx, param, value):
        raise ValueError("pc")

    @click.command(error_map={ValueError: (6, "m {exc}")})
    @click.option("--o", callback=cb)
    def cli(o):
        pass

    r = run(cli, ["--o", "1"])
    assert r.exit_code == 6
    assert r.stderr == "Error: m pc\n"


def test_top_level_param_callback_unmapped_propagates():
    err = ValueError("pc")

    def cb(ctx, param, value):
        raise err

    @click.command(error_map={KeyError: (6, None)})
    @click.option("--o", callback=cb)
    def cli(o):
        pass

    r = run(cli, ["--o", "1"])
    assert r.exception is err


def test_top_level_usage_error_with_map_unchanged():
    @click.command(error_map={Exception: (9, "m")})
    @click.option("--n", type=int)
    def cli(n):
        pass

    r = run(cli, ["--n", "x"])
    assert r.exit_code == 2
    assert "Invalid value for '--n'" in r.stderr


def test_subcommand_param_callback_uses_sub_registry():
    def cb(ctx, param, value):
        raise ValueError("pc")

    @click.group(error_map={ValueError: (4, None)})
    def g():
        pass

    @g.command(error_map={ValueError: (6, None)})
    @click.option("--o", callback=cb)
    def sub(o):
        pass

    assert run(g, ["sub", "--o", "1"]).exit_code == 6


def test_chained_each_subcommand_own_registry():
    @click.group(chain=True, error_map={ValueError: (4, None)})
    def g():
        pass

    @g.command(error_map={ValueError: (6, None)})
    def a():
        pass

    @g.command()
    def b():
        raise ValueError("b")

    assert run(g, ["a", "b"]).exit_code == 4

    @g.command(error_map={ValueError: (7, None)})
    def c():
        raise ValueError("c")

    assert run(g, ["a", "c"]).exit_code == 7


def test_nearest_nonempty_ancestor_used():
    @click.group(error_map={ValueError: (4, None)})
    def top():
        pass

    @top.group(error_map={KeyError: (5, None)})
    def mid():
        pass

    @mid.command()
    def leaf():
        raise KeyError("k")

    assert run(top, ["mid", "leaf"]).exit_code == 5

    @top.group()
    def mid2():
        pass

    @mid2.command()
    def leaf2():
        raise ValueError("v")

    assert run(top, ["mid2", "leaf2"]).exit_code == 4


def test_cleanups_run_before_message_with_original_exception():
    seen = []

    @click.command(error_map={ValueError: (4, None)})
    @click.pass_context
    def cli(ctx):
        def close():
            seen.append("closed")

        ctx.call_on_close(close)
        raise ValueError("x")

    r = run(cli)
    assert seen == ["closed"]
    assert r.exit_code == 4


def test_error_handlers_for():
    inner = click.Command("in", error_map={KeyError: (2, None)})
    mid = click.Command("mid")
    outer = click.Command("out", error_map={ValueError: (1, "m")})
    octx = click.Context(outer)
    mctx = click.Context(mid, parent=octx)
    ictx = click.Context(inner, parent=mctx)
    assert inner.error_handlers_for(ictx) == {KeyError: (2, None)}
    assert mid.error_handlers_for(mctx) == {ValueError: (1, "m")}
    plain = click.Command("p")
    assert plain.error_handlers_for(click.Context(plain)) == {}
    res = mid.error_handlers_for(mctx)
    res[OSError] = (3, None)
    assert outer.error_handlers == {ValueError: (1, "m")}
    own = inner.error_handlers_for(ictx)
    assert own is not inner.error_handlers


def test_command_collection_source():
    @click.group()
    def src():
        pass

    @src.command()
    def sub():
        raise ValueError("v")

    col = click.CommandCollection(sources=[src], error_map={ValueError: (4, None)})
    r = run(col, ["sub"])
    assert r.exit_code == 4
    assert r.stderr == "Error: v\n"


def test_guard_unmapped_exception_and_usage_error_unchanged():
    err = ValueError("v")
    r = run(make_cmd(None, err))
    assert r.exception is err

    @click.command()
    @click.option("--n", type=int)
    def cli(n):
        pass

    r = run(cli, ["--n", "x"])
    assert r.exit_code == 2
    assert "Invalid value for '--n'" in r.stderr


def test_guard_info_dict_unchanged():
    cmd = click.Command("x", error_map={ValueError: (1, None)})
    assert "error_map" not in cmd.to_info_dict(click.Context(cmd))
    assert "error_handlers" not in cmd.to_info_dict(click.Context(cmd))
