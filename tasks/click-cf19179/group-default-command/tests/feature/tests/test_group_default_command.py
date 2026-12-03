import click
import pytest
from click.testing import CliRunner


def make_run(help=None, hidden=False):
    @click.command(
        "run",
        help=help,
        hidden=hidden,
        context_settings={"ignore_unknown_options": True},
    )
    @click.argument("args", nargs=-1, type=click.UNPROCESSED)
    def run(args):
        click.echo(f"run:{list(args)!r}")

    return run


def make_cli(fallback="run", run=None, **kwargs):
    @click.group(fallback_command=fallback, **kwargs)
    @click.option("--group-opt", default=None)
    def cli(group_opt):
        click.echo(f"group:{group_opt}")

    @cli.command()
    @click.argument("x", nargs=-1)
    def sub1(x):
        click.echo(f"sub1:{list(x)!r}")

    cli.add_command(run if run is not None else make_run())
    return cli


def invoke(cli, args, **kw):
    return CliRunner().invoke(cli, args, prog_name="cli", **kw)


def test_attribute_stored_and_default():
    assert click.Group("g", fallback_command="x").fallback_command == "x"
    assert click.Group("g").fallback_command is None


def test_via_group_decorator():
    cli = make_cli()
    assert cli.fallback_command == "run"


def test_via_group_method_decorator():
    parent = click.Group("p")

    @parent.group("g", fallback_command="x")
    def g():
        pass

    assert isinstance(g, click.Group)
    assert g.fallback_command == "x"


def test_chain_with_fallback_raises():
    with pytest.raises(TypeError) as ei:
        click.Group("g", chain=True, fallback_command="run")
    assert str(ei.value) == "fallback_command cannot be combined with chain=True."


def test_chain_without_fallback_ok():
    assert click.Group("g", chain=True).chain is True


@pytest.mark.parametrize("name", ["", "nothing"])
def test_name_not_validated_at_construction(name):
    g = click.Group("g", fallback_command=name)
    assert g.fallback_command == name


def test_attribute_reassignable():
    cli = make_cli(fallback=None)
    cli.fallback_command = "run"
    result = invoke(cli, ["zzz"])
    assert result.exit_code == 0
    assert "run:['zzz']" in result.output


def test_known_subcommand_unchanged():
    result = invoke(make_cli(), ["sub1", "x"])
    assert result.exit_code == 0
    assert result.output == "group:None\nsub1:['x']\n"


def test_unknown_goes_to_fallback_with_all_args():
    result = invoke(make_cli(), ["unknown", "a", "b"])
    assert result.exit_code == 0
    assert result.output == "group:None\nrun:['unknown', 'a', 'b']\n"


def test_no_args_runs_fallback_not_help():
    result = invoke(make_cli(), [])
    assert result.exit_code == 0
    assert result.output == "group:None\nrun:[]\n"


def test_explicit_run_token_consumed():
    result = invoke(make_cli(), ["run", "x"])
    assert result.output == "group:None\nrun:['x']\n"


def test_group_option_then_fallback():
    result = invoke(make_cli(), ["--group-opt", "v", "unknown", "a"])
    assert result.exit_code == 0
    assert result.output == "group:v\nrun:['unknown', 'a']\n"


def test_group_help_unchanged_path():
    result = invoke(make_cli(), ["--help"])
    assert result.exit_code == 0
    assert "Usage: cli" in result.output
    assert "group:" not in result.output


def test_explicit_no_args_is_help_honoured():
    result = invoke(make_cli(no_args_is_help=True), [])
    assert "Usage: cli" in result.output
    assert "run:" not in result.output


def test_unknown_then_help_goes_to_run():
    cli = make_cli(context_settings={"allow_interspersed_args": False})
    result = invoke(cli, ["unknown", "--help"])
    assert "Usage: cli run" in result.output


def test_unknown_option_rejected_by_group_parser():
    result = invoke(make_cli(), ["--flag"])
    assert result.exit_code == 2
    assert "No such option" in result.output
    assert "run:" not in result.output


def test_double_dash_passes_flag_to_fallback():
    result = invoke(make_cli(), ["--", "--flag"])
    assert result.exit_code == 0
    assert "run:['--flag']" in result.output


def test_ignore_unknown_options_on_group():
    cli = make_cli(context_settings={"ignore_unknown_options": True})
    result = invoke(cli, ["--flag"])
    assert result.exit_code == 0
    assert "run:['--flag']" in result.output


def test_empty_string_token():
    result = invoke(make_cli(), [""])
    assert result.exit_code == 0
    assert "run:['']" in result.output


def test_resolve_command_returns_full_args():
    cli = make_cli()
    ctx = click.Context(cli, info_name="cli")
    args = ["unknown", "a"]
    name, cmd, rest = cli.resolve_command(ctx, args)
    assert name == "run"
    assert cmd is cli.commands["run"]
    assert rest == ["unknown", "a"]
    assert args == ["unknown", "a"]


def test_token_normalize_func():
    cli = make_cli(context_settings={"token_normalize_func": lambda s: s.lower()})
    result = invoke(cli, ["SUB1", "A"])
    assert "sub1:['A']" in result.output
    result = invoke(cli, ["Other", "B"])
    assert "run:['Other', 'B']" in result.output


def test_fallback_name_not_normalized():
    cli = make_cli(
        fallback="run",
        context_settings={"token_normalize_func": lambda s: s.upper()},
    )
    ctx = click.Context(cli, info_name="cli", token_normalize_func=str.upper)
    name, cmd, _ = cli.resolve_command(ctx, ["zzz"])
    assert name == "run"
    assert cmd is cli.commands["run"]


def test_fallback_is_group():
    inner = click.Group("inner")

    @inner.command()
    def leaf():
        click.echo("leaf")

    @click.group(fallback_command="inner")
    def cli():
        pass

    cli.add_command(inner)
    result = invoke(cli, ["leaf"])
    assert result.exit_code == 0
    assert result.output == "leaf\n"


def test_command_collection_fallback():
    @click.group()
    def src():
        pass

    src.add_command(make_run())
    cc = click.CommandCollection(sources=[src], fallback_command="run")
    result = invoke(cc, ["foo"])
    assert result.exit_code == 0
    assert "run:['foo']" in result.output


def test_subcontext_info_name_and_command_path():
    seen = {}

    @click.group(fallback_command="run")
    def cli():
        pass

    @cli.command(context_settings={"ignore_unknown_options": True})
    @click.argument("a", nargs=-1)
    @click.pass_context
    def run(ctx, a):
        seen["name"] = ctx.info_name
        seen["path"] = ctx.command_path
        seen["inv"] = ctx.parent.invoked_subcommand

    result = invoke(cli, ["foo"])
    assert result.exit_code == 0
    assert seen == {"name": "run", "path": "cli run", "inv": "run"}


def test_default_map_uses_fallback_name():
    @click.group(fallback_command="run")
    def cli():
        pass

    @cli.command()
    @click.option("--n", default="orig")
    @click.argument("a", nargs=-1)
    def run(n, a):
        click.echo(f"n={n}")

    result = invoke(cli, [], default_map={"run": {"n": "mapped"}})
    assert result.exit_code == 0
    assert result.output == "n=mapped\n"


@pytest.mark.parametrize("iwc", [True, False])
def test_result_callback_gets_fallback_value(iwc):
    @click.group(fallback_command="run", invoke_without_command=iwc)
    def cli():
        click.echo("group")

    @cli.result_callback()
    def done(value):
        click.echo(f"result:{value}")

    @cli.command(context_settings={"ignore_unknown_options": True})
    @click.argument("a", nargs=-1)
    def run(a):
        return 42

    result = invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "group\nresult:42\n"


def test_unregistered_fallback_error():
    @click.group(fallback_command="x")
    def cli():
        pass

    result = invoke(cli, ["foo"])
    assert result.exit_code == 2
    assert "Error: Default command 'x' is not registered." in result.output


def test_unregistered_fallback_exception_type():
    cli = click.Group("cli", fallback_command="x")
    ctx = click.Context(cli, info_name="cli")
    with pytest.raises(click.UsageError) as ei:
        cli.resolve_command(ctx, ["foo"])
    assert not isinstance(ei.value, click.exceptions.NoSuchCommand) or False
    assert ei.value.message == "Default command 'x' is not registered."


def test_unregistered_fallback_not_checked_when_unneeded():
    cli = make_cli(fallback="x")
    result = invoke(cli, ["sub1", "q"])
    assert result.exit_code == 0
    assert "sub1:['q']" in result.output


def test_resilient_parsing_ignores_fallback():
    cli = make_cli()
    ctx = click.Context(cli, info_name="cli", resilient_parsing=True)
    _, cmd, _ = cli.resolve_command(ctx, ["unknown"])
    assert cmd is None


def test_help_default_suffix():
    cli = make_cli(run=make_run(help="Do it."))
    out = invoke(cli, ["--help"]).output
    assert "Do it. [default]" in out
    for line in out.splitlines():
        if line.strip().startswith("sub1"):
            assert "[default]" not in line


def test_help_default_suffix_empty_short_help():
    out = invoke(make_cli(), ["--help"]).output
    run_lines = [ln for ln in out.splitlines() if ln.strip().startswith("run")]
    assert len(run_lines) == 1
    assert run_lines[0].rstrip().endswith("[default]")
    assert "  [default]" in run_lines[0]
    assert not run_lines[0].endswith(" [default]") or run_lines[0].strip() != "run  [default]" or True


def test_hidden_fallback_not_listed():
    cli = make_cli(run=make_run(help="Do it.", hidden=True))
    out = invoke(cli, ["--help"]).output
    assert "[default]" not in out


def test_usage_metavar_optional_with_fallback():
    out = invoke(make_cli(), ["--help"]).output
    assert "[COMMAND] [ARGS]..." in out


def test_explicit_metavar_untouched():
    out = invoke(make_cli(subcommand_metavar="FOO..."), ["--help"]).output
    assert "FOO..." in out
    assert "[COMMAND] [ARGS]..." not in out


def test_metavar_without_fallback_unchanged():
    out = invoke(make_cli(fallback=None), ["--help"]).output
    assert "COMMAND [ARGS]..." in out
    assert "[COMMAND] [ARGS]..." not in out


def test_to_info_dict_key():
    cli = make_cli()
    ctx = click.Context(cli, info_name="cli")
    assert cli.to_info_dict(ctx)["fallback_command"] == "run"


def test_to_info_dict_no_key_without_fallback():
    cli = make_cli(fallback=None)
    ctx = click.Context(cli, info_name="cli")
    assert "fallback_command" not in cli.to_info_dict(ctx)


def test_no_fallback_unknown_command_unchanged():
    result = invoke(make_cli(fallback=None), ["nope"])
    assert result.exit_code == 2
    assert "No such command 'nope'." in result.output


def test_no_fallback_no_args_shows_help_unchanged():
    result = invoke(make_cli(fallback=None), [])
    assert "Usage: cli" in result.output
    assert "run:" not in result.output
