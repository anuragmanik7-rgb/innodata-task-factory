import click
import pytest
from click.shell_completion import ShellComplete


def make_cli(**group_kwargs):
    @click.group(**group_kwargs)
    @click.pass_context
    def cli(ctx):
        click.echo(f"invoked={ctx.invoked_subcommand}")

    @cli.command(aliases=["rm", "del"], help="Remove an item.")
    def remove():
        click.echo("removed")

    return cli


@pytest.mark.parametrize("name", ["remove", "rm", "del"])
def test_all_names_run_callback(runner, name):
    cli = make_cli()
    result = runner.invoke(cli, [name])
    assert result.exit_code == 0
    assert result.output == f"invoked={name}\nremoved\n"


def test_decorator_returns_command():
    cli = make_cli()
    assert isinstance(cli.commands["remove"], click.Command)

    @cli.command(aliases=["x"])
    def other():
        pass

    @cli.group(aliases=["g"])
    def sub():
        pass

    assert isinstance(other, click.Command)
    assert isinstance(sub, click.Group)
    assert cli.commands["sub"] is sub


def test_group_decorator_aliases_resolve(runner):
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["g"])
    def sub():
        pass

    @sub.command()
    def leaf():
        click.echo("leaf")

    assert cli.aliases_of("sub") == ["g"]
    assert runner.invoke(cli, ["g", "leaf"]).output == "leaf\n"
    assert runner.invoke(cli, ["sub", "leaf"]).output == "leaf\n"


def test_group_decorator_without_aliases_registers(runner):
    @click.group()
    def cli():
        pass

    @cli.group()
    def sub():
        pass

    @cli.group(name="named")
    def other():
        pass

    assert cli.commands["sub"] is sub
    assert cli.commands["named"] is other
    assert cli.aliases_of("sub") == []


def test_bare_decorators_still_work(runner):
    @click.group()
    def cli():
        pass

    @cli.command
    def foo():
        click.echo("foo")

    @cli.group
    def bar():
        pass

    assert isinstance(foo, click.Command)
    assert cli.commands["foo"] is foo
    assert cli.commands["bar"] is bar
    assert runner.invoke(cli, ["foo"]).output == "foo\n"


def test_command_callable_with_aliases_rejected():
    cli = click.Group("cli")
    with pytest.raises(AssertionError) as e:
        cli.command(lambda: None, aliases=["x"])
    assert "aliases" in str(e.value)


def test_group_callable_with_aliases_rejected():
    cli = click.Group("cli")
    with pytest.raises(AssertionError) as e:
        cli.group(lambda: None, aliases=["x"])
    assert "aliases" in str(e.value)


def test_add_command_returns_none():
    g = click.Group("g")
    c = click.Command("c")
    assert g.add_command(c, aliases=["a"]) is None
    assert g.add_command(c, "d", aliases=("b",)) is None


def test_usage_uses_typed_name(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm"])
    @click.argument("x")
    def remove(x):
        pass

    result = runner.invoke(cli, ["rm"])
    assert result.exit_code == 2
    assert "Usage: cli rm [OPTIONS] X" in result.output


def test_default_map_uses_typed_name(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm"])
    @click.option("--n", default="orig")
    def remove(n):
        click.echo(n)

    result = runner.invoke(cli, ["rm"], default_map={"rm": {"n": "mapped"}})
    assert result.output == "mapped\n"
    result = runner.invoke(cli, ["remove"], default_map={"rm": {"n": "mapped"}})
    assert result.output == "orig\n"


def test_listing_and_lookup():
    cli = make_cli()
    ctx = click.Context(cli)
    assert cli.list_commands(ctx) == ["remove"]
    assert list(cli.commands) == ["remove"]
    assert cli.get_command(ctx, "rm") is cli.get_command(ctx, "remove")
    assert cli.get_command(ctx, "del") is cli.commands["remove"]
    assert cli.aliases_of("remove") == ["rm", "del"]


def test_aliases_of_edge_cases():
    cli = make_cli()
    assert cli.aliases_of("rm") == []
    assert cli.aliases_of("nope") == []
    lst = cli.aliases_of("remove")
    lst.append("zzz")
    assert cli.aliases_of("remove") == ["rm", "del"]
    g = click.Group("g")
    g.add_command(click.Command("c"))
    assert g.aliases_of("c") == []


def test_primary_takes_precedence():
    g = click.Group("g")
    a = click.Command("a")
    b = click.Command("b")
    g.add_command(a, aliases=["x"])
    g.commands["x"] = b
    assert g.get_command(click.Context(g), "x") is b


def test_reregister_replaces_aliases():
    g = click.Group("g")
    g.add_command(click.Command("a"), aliases=["x", "y"])
    new = click.Command("a")
    g.add_command(new, aliases=["x", "z"])
    ctx = click.Context(g)
    assert g.aliases_of("a") == ["x", "z"]
    assert g.get_command(ctx, "y") is None
    assert g.get_command(ctx, "z") is new
    g.add_command(click.Command("a"))
    assert g.aliases_of("a") == []
    assert g.get_command(ctx, "x") is None


def test_same_command_multiple_names():
    g = click.Group("g")
    c = click.Command("c")
    g.add_command(c, "one", aliases=["o"])
    g.add_command(c, "two", aliases=["t"])
    ctx = click.Context(g)
    assert g.aliases_of("one") == ["o"]
    assert g.aliases_of("two") == ["t"]
    assert g.get_command(ctx, "o") is c
    assert g.get_command(ctx, "t") is c


def test_none_and_empty_aliases():
    g = click.Group("g")
    for i, al in enumerate([None, [], ()]):
        g.add_command(click.Command(f"c{i}"), aliases=al)
        assert g.aliases_of(f"c{i}") == []


def test_tuple_aliases_and_case_sensitive():
    g = click.Group("g")
    g.add_command(click.Command("c"), aliases=("rm", "RM"))
    assert g.aliases_of("c") == ["rm", "RM"]


def test_chain_mode_error_first():
    inner = click.Group("inner", chain=True)
    inner.add_command(click.Command("a"))
    with pytest.raises(RuntimeError):
        inner.add_command(click.Group("sub"), aliases=["s"])
    assert inner.aliases_of("sub") == []


def test_help_listing(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"], help="Remove an item.")
    def remove():
        pass

    @cli.command(help="Plain.")
    def add():
        pass

    @cli.command(aliases=["h"], hidden=True)
    def hid():
        pass

    result = runner.invoke(cli, ["--help"])
    assert "  remove (rm, del)  Remove an item." in result.output
    assert "  add               Plain." in result.output
    assert "hid" not in result.output
    assert "h)" not in result.output
    assert "\n  rm" not in result.output
    assert "\n  del" not in result.output


def test_chain_mode(runner):
    @click.group(chain=True)
    @click.pass_context
    def cli(ctx):
        click.echo(f"invoked={ctx.invoked_subcommand}")

    @cli.command(aliases=["rm"])
    def remove():
        click.echo("removed")

    result = runner.invoke(cli, ["rm", "remove"])
    assert result.exit_code == 0
    assert result.output == "invoked=*\nremoved\nremoved\n"


def test_token_normalize(runner):
    cli = make_cli(context_settings={"token_normalize_func": str.lower})
    result = runner.invoke(cli, ["RM"])
    assert result.exit_code == 0
    assert "removed" in result.output
    result = runner.invoke(cli, ["REMOVE"])
    assert "removed" in result.output


def test_normalize_does_not_touch_registered_aliases(runner):
    cli = click.Group("cli", context_settings={"token_normalize_func": str.lower})

    @cli.command(aliases=["RM"])
    def remove():
        click.echo("removed")

    assert runner.invoke(cli, ["rm"]).exit_code == 2
    assert runner.invoke(cli, ["RM"]).output == "removed\n"


def test_no_such_command_suggestions(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["remvv"])
    def remove():
        pass

    result = runner.invoke(cli, ["remvo"])
    assert result.exit_code == 2
    assert "No such command 'remvo'." in result.output
    assert "remove" in result.output
    assert "remvv" not in result.output


def test_to_info_dict():
    cli = make_cli()

    @cli.command()
    def plain():
        pass

    info = cli.to_info_dict(click.Context(cli))
    assert info["aliases"] == {"remove": ["rm", "del"]}
    assert set(info["commands"]) == {"remove", "plain"}

    g = click.Group("g")
    g.add_command(click.Command("c"))
    assert "aliases" not in g.to_info_dict(click.Context(g))


def complete(cli, args, incomplete):
    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    return [(i.value, i.help) for i in comp.get_completions(args, incomplete)]


def test_completion():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"], help="Remove it.")
    def remove():
        pass

    @cli.command(aliases=["hh"], hidden=True)
    def hid():
        pass

    assert complete(cli, [], "") == [
        ("remove", "Remove it."),
        ("rm", "Remove it."),
        ("del", "Remove it."),
    ]
    assert complete(cli, [], "r") == [
        ("remove", "Remove it."),
        ("rm", "Remove it."),
    ]


def test_completion_skips_unresolvable_listed_names():
    class G(click.Group):
        def list_commands(self, ctx):
            return ["ghost", "real"]

    g = G("cli")
    g.add_command(click.Command("real", help="Real."), aliases=["rl"])
    assert complete(g, [], "") == [("real", "Real."), ("rl", "Real.")]


def test_completion_chain_alias_keeps_primary():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["rm"])
    def remove():
        pass

    @cli.command()
    def other():
        pass

    values = [v for v, _ in complete(cli, ["rm"], "")]
    assert "remove" in values
    assert "other" in values
    values = [v for v, _ in complete(cli, ["remove"], "")]
    assert "remove" not in values
    assert "other" in values


def test_completion_unchanged_without_aliases():
    @click.group()
    def cli():
        pass

    @cli.command(help="A.")
    def a():
        pass

    assert complete(cli, [], "") == [("a", "A.")]


def test_type_errors():
    g = click.Group("g")
    c = click.Command("c")
    with pytest.raises(TypeError) as e:
        g.add_command(c, aliases="rm")
    assert str(e.value) == "'aliases' must be a sequence of strings, not a string."
    with pytest.raises(TypeError) as e:
        g.add_command(c, aliases=["ok", 1])
    assert str(e.value) == "Alias must be a string, got int."
    with pytest.raises(ValueError) as e:
        g.add_command(c, aliases=[""])
    assert str(e.value) == "Alias must not be empty."
    assert "c" not in g.commands


def test_missing_name_still_errors():
    g = click.Group("g")
    with pytest.raises(TypeError, match="Command has no name."):
        g.add_command(click.Command(None), aliases=["x"])


def test_conflicts():
    g = click.Group("g")
    g.add_command(click.Command("a"), aliases=["x"])
    msg = "Alias '{}' conflicts with an existing command."
    with pytest.raises(ValueError) as e:
        g.add_command(click.Command("b"), aliases=["a"])
    assert str(e.value) == msg.format("a")
    with pytest.raises(ValueError) as e:
        g.add_command(click.Command("b"), aliases=["x"])
    assert str(e.value) == msg.format("x")
    with pytest.raises(ValueError) as e:
        g.add_command(click.Command("b"), aliases=["b"])
    assert str(e.value) == msg.format("b")
    with pytest.raises(ValueError) as e:
        g.add_command(click.Command("b"), aliases=["y", "y"])
    assert str(e.value) == msg.format("y")
    with pytest.raises(ValueError) as e:
        g.add_command(click.Command("x"))
    assert str(e.value) == "Command name 'x' conflicts with an existing alias."
    assert list(g.commands) == ["a"]
    assert g.aliases_of("a") == ["x"]


def test_reregister_own_alias_ok_but_own_name_conflicts():
    g = click.Group("g")
    g.add_command(click.Command("a"), aliases=["x"])
    g.add_command(click.Command("a"), aliases=["x"])
    assert g.aliases_of("a") == ["x"]
    with pytest.raises(ValueError):
        g.add_command(click.Command("a"), aliases=["a"])


def test_check_order_type_before_name_conflict():
    g = click.Group("g")
    g.add_command(click.Command("a"), aliases=["x"])
    with pytest.raises(TypeError):
        g.add_command(click.Command("x"), aliases="zz")


def test_commands_dict_has_no_aliases_and_guard():
    g = click.Group("g", commands={"a": click.Command("a")})
    assert g.aliases_of("a") == []
    g.add_command(click.Command("b"), "c")
    assert sorted(g.commands) == ["a", "c"]


def test_command_collection_aliases(runner):
    src = click.Group("src")

    @src.command(aliases=["s"])
    def sc():
        click.echo("sc")

    coll = click.CommandCollection(sources=[src])

    @coll.command(aliases=["o"], help="Own.")
    def own():
        click.echo("own")

    assert runner.invoke(coll, ["s"]).output == "sc\n"
    assert runner.invoke(coll, ["o"]).output == "own\n"
    assert coll.aliases_of("own") == ["o"]
    assert coll.aliases_of("sc") == []
    helptext = runner.invoke(coll, ["--help"]).output
    assert "own (o)" in helptext
    assert "sc (s)" not in helptext


def test_group_subclass_overrides_get_command():
    class G(click.Group):
        def get_command(self, ctx, cmd_name):
            return None

    g = G("g")
    g.add_command(click.Command("a"), aliases=["x"])
    assert g.get_command(click.Context(g), "x") is None


def test_unknown_command_unchanged(runner):
    cli = make_cli()
    result = runner.invoke(cli, ["zzz"])
    assert result.exit_code == 2
    assert "No such command 'zzz'." in result.output
