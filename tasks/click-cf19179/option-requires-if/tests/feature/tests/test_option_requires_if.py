import click
import pytest
from click.testing import CliRunner


def make_cli(a_kwargs=None, b_kwargs=None, extra=None):
    @click.command()
    @click.option("--a", **(a_kwargs or {}))
    @click.option("--b", **(b_kwargs or {}))
    def cli(a, b):
        click.echo(f"a={a} b={b}")

    return cli


def test_attributes_defaults():
    opt = click.Option(["--a"])
    assert opt.needs_options == []
    assert opt.conflicts_with_options == []


def test_attributes_preserve_order_and_duplicates():
    opt = click.Option(
        ["--a"], needs_options=("b", "c", "b"), conflicts_with_options=["d", "d"]
    )
    assert opt.needs_options == ["b", "c", "b"]
    assert opt.conflicts_with_options == ["d", "d"]
    assert isinstance(opt.needs_options, list)


def test_empty_sequences_become_empty_lists():
    opt = click.Option(["--a"], needs_options=(), conflicts_with_options=[])
    assert opt.needs_options == []
    assert opt.conflicts_with_options == []


def test_needs_string_rejected():
    with pytest.raises(TypeError) as ei:
        click.Option(["--a"], needs_options="b")
    assert str(ei.value) == (
        "'needs_options' must be a sequence of parameter names, not a string."
    )


def test_conflicts_string_rejected():
    with pytest.raises(TypeError) as ei:
        click.Option(["--a"], conflicts_with_options="b")
    assert str(ei.value) == (
        "'conflicts_with_options' must be a sequence of parameter names, "
        "not a string."
    )


def test_argument_rejects_keyword():
    with pytest.raises(TypeError):
        click.Argument(["src"], needs_options=["b"])


def test_needs_basic(runner):
    cli = make_cli({"needs_options": ["b"]})
    r = runner.invoke(cli, [])
    assert r.exit_code == 0
    r = runner.invoke(cli, ["--a", "1"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires '--b'." in r.output
    assert "Usage:" in r.output
    r = runner.invoke(cli, ["--a", "1", "--b", "2"])
    assert r.exit_code == 0
    assert r.output == "a=1 b=2\n"
    r = runner.invoke(cli, ["--b", "2"])
    assert r.exit_code == 0


def test_needs_satisfied_by_envvar():
    @click.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b", envvar="B")
    def cli(a, b):
        click.echo("ok")

    r = CliRunner(env={"B": "2"}).invoke(cli, ["--a", "1"])
    assert r.exit_code == 0
    assert r.output == "ok\n"


def test_default_on_target_does_not_satisfy():
    cli = make_cli({"needs_options": ["b"]}, {"default": "x"})
    r = CliRunner().invoke(cli, ["--a", "1"])
    assert r.exit_code == 2
    assert "Option '--a' requires '--b'." in r.output


def test_default_on_declarer_does_not_trigger():
    cli = make_cli({"default": "x", "needs_options": ["b"]})
    r = CliRunner().invoke(cli, [])
    assert r.exit_code == 0


def test_default_map_does_not_trigger():
    cli = make_cli({"needs_options": ["b"]})
    r = CliRunner().invoke(cli, [], default_map={"a": "1"})
    assert r.exit_code == 0


def test_flag_env_false_counts_as_given():
    @click.command()
    @click.option("--a", is_flag=True, envvar="A", needs_options=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo("ok")

    r = CliRunner(env={"A": "0"}).invoke(cli, [])
    assert r.exit_code == 2
    assert "Option '--a' requires '--b'." in r.output


def test_conflict_basic(runner):
    cli = make_cli({"conflicts_with_options": ["b"]})
    r = runner.invoke(cli, ["--a", "1", "--b", "2"])
    assert r.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--b'." in r.output
    assert runner.invoke(cli, ["--a", "1"]).exit_code == 0
    assert runner.invoke(cli, ["--b", "1"]).exit_code == 0


def test_needs_order_first_missing_reported():
    @click.command()
    @click.option("--a", needs_options=["b", "c"])
    @click.option("--b")
    @click.option("--c")
    def cli(a, b, c):
        pass

    r = CliRunner().invoke(cli, ["--a", "1"])
    assert "requires '--b'." in r.output
    r = CliRunner().invoke(cli, ["--a", "1", "--b", "2"])
    assert "requires '--c'." in r.output


def test_needs_checked_before_conflicts():
    @click.command()
    @click.option("--a", needs_options=["b"], conflicts_with_options=["c"])
    @click.option("--b")
    @click.option("--c")
    def cli(a, b, c):
        pass

    r = CliRunner().invoke(cli, ["--a", "1", "--c", "2"])
    assert "Option '--a' requires '--b'." in r.output
    assert "cannot be used" not in r.output


@pytest.mark.parametrize("args", [["--b", "1", "--a", "2"], ["--a", "2", "--b", "1"]])
def test_mutual_conflict_single_error(args):
    @click.command()
    @click.option("--a", conflicts_with_options=["b"])
    @click.option("--b", conflicts_with_options=["a"])
    def cli(a, b):
        pass

    r = CliRunner().invoke(cli, args)
    assert r.exit_code == 2
    assert "Option '--a' cannot be used together with '--b'." in r.output
    assert "Option '--b'" not in r.output


def test_argument_target_uses_human_name():
    @click.command()
    @click.option("--a", needs_options=["src"])
    @click.argument("src", required=False)
    def cli(a, src):
        pass

    r = CliRunner().invoke(cli, ["--a", "1"])
    assert r.exit_code == 2
    assert "Option '--a' requires 'SRC'." in r.output
    assert CliRunner().invoke(cli, ["--a", "1", "f"]).exit_code == 0


def test_hints_prefer_long_spelling():
    @click.command()
    @click.option("-a", "--alpha", needs_options=["shout", "x"])
    @click.option("--shout/--no-shout")
    @click.option("-x")
    def cli(alpha, shout, x):
        pass

    r = CliRunner().invoke(cli, ["-a", "1"])
    assert "Option '--alpha' requires '--shout'." in r.output
    r = CliRunner().invoke(cli, ["-a", "1", "--no-shout"])
    assert "Option '--alpha' requires '-x'." in r.output


def test_required_error_comes_first():
    @click.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    @click.option("--c", required=True)
    def cli(a, b, c):
        pass

    r = CliRunner().invoke(cli, ["--a", "1"])
    assert r.exit_code == 2
    assert "Missing option '--c'" in r.output
    assert "requires" not in r.output


def test_unknown_name_type_error():
    @click.command()
    @click.option("--a", needs_options=["zzz"])
    def cli(a):
        pass

    r = CliRunner().invoke(cli, [])
    assert isinstance(r.exception, TypeError)
    assert str(r.exception) == "Option '--a' refers to unknown parameter 'zzz'."


def test_unknown_conflict_name_type_error():
    @click.command()
    @click.option("--a", conflicts_with_options=["zzz"])
    def cli(a):
        pass

    r = CliRunner().invoke(cli, [])
    assert isinstance(r.exception, TypeError)
    assert str(r.exception) == "Option '--a' refers to unknown parameter 'zzz'."


def test_self_reference_type_error():
    @click.command()
    @click.option("--a", conflicts_with_options=["a"])
    def cli(a):
        pass

    r = CliRunner().invoke(cli, [])
    assert isinstance(r.exception, TypeError)
    assert str(r.exception) == "Option '--a' refers to itself."


def test_resilient_parsing_skips_everything():
    cli = make_cli({"needs_options": ["b", "zzz"]})
    ctx = cli.make_context("cli", ["--a", "1"], resilient_parsing=True)
    assert ctx.params["a"] == "1"


def test_group_rules_do_not_see_subcommand():
    @click.group()
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    def grp(a, b):
        pass

    @grp.command()
    @click.option("--b")
    def sub(b):
        click.echo("sub")

    r = CliRunner().invoke(grp, ["--a", "1", "sub", "--b", "2"])
    assert r.exit_code == 2
    assert "Option '--a' requires '--b'." in r.output


def test_subcommand_rules_enforced():
    @click.group()
    def grp():
        pass

    @grp.command()
    @click.option("--a", conflicts_with_options=["b"])
    @click.option("--b")
    def sub(a, b):
        pass

    r = CliRunner().invoke(grp, ["sub", "--a", "1", "--b", "2"])
    assert r.exit_code == 2
    assert "cannot be used together with '--b'" in r.output


def test_help_bypasses_rules(runner):
    cli = make_cli({"needs_options": ["b"]})
    r = runner.invoke(cli, ["--a", "1", "--help"])
    assert r.exit_code == 0
    assert "Usage:" in r.output
    assert "requires" not in r.output


def test_rule_check_before_extra_argument_error():
    cli = make_cli({"needs_options": ["b"]})
    r = CliRunner().invoke(cli, ["--a", "1", "extra"])
    assert "Option '--a' requires '--b'." in r.output
    assert "unexpected extra" not in r.output


def test_count_and_multiple_given():
    @click.command()
    @click.option("-v", count=True, needs_options=["m"])
    @click.option("--m", multiple=True)
    def cli(v, m):
        click.echo("ok")

    assert CliRunner().invoke(cli, []).exit_code == 0
    assert CliRunner().invoke(cli, ["-v"]).exit_code == 2
    assert CliRunner().invoke(cli, ["-v", "--m", "x"]).exit_code == 0


def test_to_info_dict_keys():
    plain = click.Option(["--a"]).to_info_dict()
    assert "needs_options" not in plain
    assert "conflicts_with_options" not in plain
    d = click.Option(["--a"], needs_options=["b"]).to_info_dict()
    assert d["needs_options"] == ["b"]
    assert d["conflicts_with_options"] == []
    d = click.Option(["--a"], conflicts_with_options=["c"]).to_info_dict()
    assert d["needs_options"] == []
    assert d["conflicts_with_options"] == ["c"]


def test_no_rules_unchanged_behaviour(runner):
    cli = make_cli()
    r = runner.invoke(cli, ["--a", "1"])
    assert r.exit_code == 0
    assert r.output == "a=1 b=None\n"
