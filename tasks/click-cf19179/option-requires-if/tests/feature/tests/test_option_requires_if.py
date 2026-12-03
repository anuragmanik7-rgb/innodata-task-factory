import click
import pytest
from click.testing import CliRunner


def make_user_cli(**pw_kwargs):
    @click.command()
    @click.option("--user", needs_options=["password"])
    @click.option("--password", **pw_kwargs)
    def cli(user, password):
        click.echo(f"{user}/{password}")

    return cli


def test_attributes_default_empty():
    opt = click.Option(["--a"])
    assert opt.needs_options == []
    assert opt.conflicts_with_options == []


def test_attributes_none_and_empty():
    opt = click.Option(["--a"], needs_options=None, conflicts_with_options=())
    assert opt.needs_options == []
    assert opt.conflicts_with_options == []


def test_attributes_keep_order_as_list():
    opt = click.Option(
        ["--a"], needs_options=("z", "b"), conflicts_with_options=("y", "c")
    )
    assert opt.needs_options == ["z", "b"]
    assert opt.conflicts_with_options == ["y", "c"]
    assert isinstance(opt.needs_options, list)


def test_string_needs_raises():
    with pytest.raises(TypeError) as ei:
        click.Option(["--a"], needs_options="b")
    assert str(ei.value) == "'needs_options' must be a sequence of names, not a string."


def test_string_conflicts_raises():
    with pytest.raises(TypeError) as ei:
        click.Option(["--a"], conflicts_with_options="b")
    assert (
        str(ei.value)
        == "'conflicts_with_options' must be a sequence of names, not a string."
    )


def test_missing_need_fails():
    result = CliRunner().invoke(make_user_cli(), ["--user", "bob"])
    assert result.exit_code == 2
    assert result.output.rstrip().endswith("Error: Option '--user' requires '--password'.")
    assert "Usage:" in result.output


def test_need_satisfied():
    result = CliRunner().invoke(make_user_cli(), ["--user", "bob", "--password", "x"])
    assert result.exit_code == 0
    assert result.output == "bob/x\n"


def test_rule_not_checked_when_owner_not_given():
    runner = CliRunner()
    result = runner.invoke(make_user_cli(), [])
    assert result.exit_code == 0
    assert result.output == "None/None\n"
    result = runner.invoke(make_user_cli(), ["--password", "x"])
    assert result.exit_code == 0


def test_default_does_not_satisfy_need():
    result = CliRunner().invoke(make_user_cli(default="x"), ["--user", "bob"])
    assert result.exit_code == 2
    assert "Option '--user' requires '--password'." in result.output


def test_envvar_satisfies_need():
    result = CliRunner(env={"PW": "x"}).invoke(
        make_user_cli(envvar="PW"), ["--user", "bob"]
    )
    assert result.exit_code == 0
    assert result.output == "bob/x\n"


def test_default_owner_does_not_trigger():
    @click.command()
    @click.option("--user", default="bob", needs_options=["password"])
    @click.option("--password")
    def cli(user, password):
        click.echo(f"{user}/{password}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "bob/None\n"


def test_default_map_does_not_count():
    result = CliRunner().invoke(
        make_user_cli(), ["--user", "bob"], default_map={"password": "x"}
    )
    assert result.exit_code == 2


def test_envvar_owner_triggers():
    @click.command()
    @click.option("--user", envvar="U", needs_options=["password"])
    @click.option("--password")
    def cli(user, password):
        pass

    result = CliRunner(env={"U": "bob"}).invoke(cli, [])
    assert result.exit_code == 2
    assert "Option '--user' requires '--password'." in result.output


def make_conflict_cli(both=False):
    @click.command()
    @click.option(
        "--json", "as_json", is_flag=True, conflicts_with_options=["as_csv"]
    )
    @click.option(
        "--csv",
        "as_csv",
        is_flag=True,
        conflicts_with_options=["as_json"] if both else None,
    )
    def cli(as_json, as_csv):
        click.echo("ok")

    return cli


def test_conflict_fails():
    result = CliRunner().invoke(make_conflict_cli(), ["--json", "--csv"])
    assert result.exit_code == 2
    assert result.output.rstrip().endswith(
        "Error: Option '--json' cannot be used together with '--csv'."
    )


@pytest.mark.parametrize("args", [["--json"], ["--csv"], []])
def test_conflict_single_ok(args):
    result = CliRunner().invoke(make_conflict_cli(), args)
    assert result.exit_code == 0
    assert result.output == "ok\n"


def test_mutual_conflict_reported_once_with_earlier_subject():
    result = CliRunner().invoke(make_conflict_cli(both=True), ["--csv", "--json"])
    assert result.exit_code == 2
    assert result.output.count("cannot be used together") == 1
    assert "Option '--json' cannot be used together with '--csv'." in result.output


def test_needs_reported_before_conflicts_and_first_only():
    @click.command()
    @click.option("--a", needs_options=["b", "c"], conflicts_with_options=["d"])
    @click.option("--b")
    @click.option("--c")
    @click.option("--d")
    def cli(a, b, c, d):
        pass

    result = CliRunner().invoke(cli, ["--a", "1", "--d", "1"])
    assert result.exit_code == 2
    assert "Option '--a' requires '--b'." in result.output
    result = CliRunner().invoke(cli, ["--a", "1", "--b", "1", "--d", "1"])
    assert "Option '--a' requires '--c'." in result.output


def test_flag_pair_false_is_given_and_hint():
    @click.command()
    @click.option("--shout/--no-shout", needs_options=["name"])
    @click.option("--name")
    def cli(shout, name):
        pass

    result = CliRunner().invoke(cli, ["--no-shout"])
    assert result.exit_code == 2
    assert "Option '--shout' requires '--name'." in result.output


def test_hint_short_only_option():
    @click.command()
    @click.option("-x", "xx", needs_options=["yy"])
    @click.option("-y", "yy")
    def cli(xx, yy):
        pass

    result = CliRunner().invoke(cli, ["-x", "1"])
    assert "Option '-x' requires '-y'." in result.output


def test_unknown_name_type_error():
    @click.command()
    @click.option("--a", needs_options=["zzz"])
    def cli(a):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == "Option '--a' refers to unknown parameter 'zzz'."


def test_unknown_validated_even_if_not_given_conflicts_list():
    @click.command()
    @click.option("--a", conflicts_with_options=["zzz"])
    def cli(a):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert isinstance(result.exception, TypeError)
    assert "unknown parameter 'zzz'" in str(result.exception)


def test_argument_self_and_help_are_unknown():
    for target in ["arg", "a", "help"]:

        @click.command()
        @click.option("--a", needs_options=[target])
        @click.argument("arg", required=False)
        def cli(a, arg):
            pass

        result = CliRunner().invoke(cli, [])
        assert isinstance(result.exception, TypeError)
        assert str(result.exception) == (
            f"Option '--a' refers to unknown parameter '{target}'."
        )


def test_resilient_parsing_skips_all():
    @click.command()
    @click.option("--a", needs_options=["zzz"])
    def cli(a):
        pass

    with cli.make_context("cli", [], resilient_parsing=True) as ctx:
        assert ctx.params["a"] is None

    cmd = make_user_cli()
    with cmd.make_context("cli", ["--user", "x"], resilient_parsing=True):
        pass


def test_required_missing_takes_priority():
    @click.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    @click.option("--c", required=True)
    def cli(a, b, c):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert result.exit_code == 2
    assert "Missing option '--c'" in result.output
    assert "requires" not in result.output


def test_help_wins_and_unchanged():
    runner = CliRunner()

    @click.command()
    @click.option("--a", needs_options=["b"], help="the a")
    @click.option("--b")
    def cli(a, b):
        pass

    @click.command()
    @click.option("--a", help="the a")
    @click.option("--b")
    def plain(a, b):
        pass

    result = runner.invoke(cli, ["--a", "1", "--help"])
    assert result.exit_code == 0
    assert "Usage:" in result.output
    assert "requires" not in result.output
    plain_out = runner.invoke(plain, ["--help"]).output
    cli_out = result.output
    assert cli_out.split("\n", 1)[1] == plain_out.split("\n", 1)[1]


def test_multiple_and_count_given():
    @click.command()
    @click.option("--tag", multiple=True, needs_options=["verbose"])
    @click.option("-v", "--verbose", count=True)
    def cli(tag, verbose):
        click.echo(f"{tag}/{verbose}")

    runner = CliRunner()
    assert runner.invoke(cli, ["--tag", "x"]).exit_code == 2
    result = runner.invoke(cli, ["--tag", "x", "-v"])
    assert result.exit_code == 0


def test_auto_envvar_prefix():
    @click.command()
    @click.option("--user", needs_options=["password"])
    @click.option("--password")
    def cli(user, password):
        click.echo(f"{user}/{password}")

    runner = CliRunner(env={"APP_PASSWORD": "x"})
    result = runner.invoke(cli, ["--user", "bob"], auto_envvar_prefix="APP")
    assert result.exit_code == 0
    assert result.output == "bob/x\n"


def test_prompt_does_not_satisfy():
    @click.command()
    @click.option("--user", needs_options=["password"])
    @click.option("--password", prompt=True)
    def cli(user, password):
        click.echo("ran")

    result = CliRunner().invoke(cli, ["--user", "bob"], input="secret\n")
    assert result.exit_code == 2
    assert "Option '--user' requires '--password'." in result.output


def test_subcommands_independent():
    @click.group()
    def grp():
        pass

    @grp.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    def sub(a, b):
        click.echo("sub")

    @grp.command()
    @click.option("--b")
    def other(b):
        click.echo("other")

    runner = CliRunner()
    assert runner.invoke(grp, ["sub", "--a", "1"]).exit_code == 2
    assert runner.invoke(grp, ["sub", "--a", "1", "--b", "2"]).output == "sub\n"
    assert runner.invoke(grp, ["other", "--b", "2"]).output == "other\n"


def test_repeated_names_reported_once():
    @click.command()
    @click.option("--a", needs_options=["b", "b"])
    @click.option("--b")
    def cli(a, b):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert result.exit_code == 2
    assert result.output.count("requires") == 1


def test_to_info_dict_keys():
    opt = click.Option(["--a"], needs_options=["b"])
    info = opt.to_info_dict()
    assert info["needs_options"] == ["b"]
    assert info["conflicts_with_options"] == []
    opt = click.Option(["--a"], conflicts_with_options=["c", "b"])
    info = opt.to_info_dict()
    assert info["needs_options"] == []
    assert info["conflicts_with_options"] == ["c", "b"]


def test_to_info_dict_unchanged_without_rules():
    info = click.Option(["--a"]).to_info_dict()
    assert "needs_options" not in info
    assert "conflicts_with_options" not in info
    info = click.Option(["--a"], needs_options=[]).to_info_dict()
    assert "needs_options" not in info


def test_plain_option_unchanged():
    @click.command()
    @click.option("--a")
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}{b}")

    result = CliRunner().invoke(cli, ["--a", "1", "--b", "2"])
    assert result.output == "12\n"
    result = CliRunner().invoke(cli, ["x"])
    assert result.exit_code == 2
    assert "Got unexpected extra argument (x)" in result.output
