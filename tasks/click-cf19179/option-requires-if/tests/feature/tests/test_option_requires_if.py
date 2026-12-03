import click
import pytest
from click.testing import CliRunner


def _need_cli():
    @click.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    return cli


def _conflict_cli():
    @click.command()
    @click.option("--a", conflicts_with_options=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    return cli


@pytest.mark.parametrize(
    ("args", "output"),
    [
        ([], "None|None\n"),
        (["--b", "1"], "None|1\n"),
        (["--a", "1", "--b", "2"], "1|2\n"),
        (["--b", "2", "--a", "1"], "1|2\n"),
    ],
)
def test_needs_success(args, output):
    result = CliRunner().invoke(_need_cli(), args)
    assert result.exit_code == 0
    assert result.output == output


def test_needs_failure_message():
    result = CliRunner().invoke(_need_cli(), ["--a", "1"])
    assert result.exit_code == 2
    assert "Usage: cli [OPTIONS]" in result.output
    assert "Error: Option '--a' requires '--b'." in result.output


def test_conflict_failure_and_ok():
    runner = CliRunner()
    result = runner.invoke(_conflict_cli(), ["--a", "1", "--b", "2"])
    assert result.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--b'." in result.output
    assert runner.invoke(_conflict_cli(), ["--a", "1"]).exit_code == 0
    assert runner.invoke(_conflict_cli(), ["--b", "1"]).exit_code == 0


def test_default_on_holder_does_not_trigger():
    @click.command()
    @click.option("--a", default="x", needs_options=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "x|None\n"


def test_default_on_required_does_not_satisfy():
    @click.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b", default="y")
    def cli(a, b):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert result.exit_code == 2
    assert "Option '--a' requires '--b'." in result.output


def test_envvar_counts_as_given():
    @click.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b", envvar="B")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    result = CliRunner().invoke(cli, ["--a", "1"], env={"B": "2"})
    assert result.exit_code == 0
    assert result.output == "1|2\n"


def test_holder_from_envvar():
    @click.command()
    @click.option("--a", envvar="A", needs_options=["b"])
    @click.option("--b")
    def cli(a, b):
        pass

    result = CliRunner().invoke(cli, [], env={"A": "1"})
    assert result.exit_code == 2
    assert "Option '--a' requires '--b'." in result.output


def test_default_map_not_given():
    @click.command(context_settings={"default_map": {"a": "1"}})
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "1|None\n"


def test_prompt_not_given():
    @click.command()
    @click.option("--a", prompt=True, needs_options=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo(f"{a}|{b}")

    result = CliRunner().invoke(cli, [], input="v\n")
    assert result.exit_code == 0
    assert "v|None" in result.output


def test_first_missing_need_reported():
    @click.command()
    @click.option("--a", needs_options=["b", "c"])
    @click.option("--b")
    @click.option("--c")
    def cli(a, b, c):
        pass

    result = CliRunner().invoke(cli, ["--a", "1", "--c", "3"])
    assert "Option '--a' requires '--b'." in result.output
    result = CliRunner().invoke(cli, ["--a", "1"])
    assert "Option '--a' requires '--b'." in result.output


def test_need_checked_before_conflict():
    @click.command()
    @click.option("--a", needs_options=["b"], conflicts_with_options=["c"])
    @click.option("--b")
    @click.option("--c")
    def cli(a, b, c):
        pass

    result = CliRunner().invoke(cli, ["--a", "1", "--c", "3"])
    assert "Option '--a' requires '--b'." in result.output


def test_symmetric_conflict_reported_once():
    @click.command()
    @click.option("--b", conflicts_with_options=["a"])
    @click.option("--a", conflicts_with_options=["b"])
    def cli(a, b):
        pass

    result = CliRunner().invoke(cli, ["--a", "1", "--b", "2"])
    assert result.exit_code == 2
    assert result.output.count("cannot be used together") == 1
    assert "Option '--b' cannot be used together with '--a'." in result.output


def test_earlier_holder_conflict_beats_later_requirement():
    @click.command()
    @click.option("--a", conflicts_with_options=["b"])
    @click.option("--b")
    @click.option("--c", needs_options=["d"])
    @click.option("--d")
    def cli(a, b, c, d):
        pass

    result = CliRunner().invoke(cli, ["--c", "1", "--b", "2", "--a", "3"])
    assert "Option '--a' cannot be used together with '--b'." in result.output


def test_hint_uses_first_opt_spelling():
    @click.command()
    @click.option("-a", "--alpha", needs_options=["output_file"])
    @click.option("--output-file", "-o")
    def cli(alpha, output_file):
        pass

    result = CliRunner().invoke(cli, ["-a", "1"])
    assert "Option '-a' requires '--output-file'." in result.output


def test_argument_referenced_by_name():
    @click.command()
    @click.option("--a", needs_options=["src"])
    @click.argument("src", required=False)
    def cli(a, src):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert result.exit_code == 2
    assert "Option '--a' requires 'src'." in result.output


def test_unknown_name_typeerror():
    @click.command()
    @click.option("--a", needs_options=["zzz"])
    def cli(a):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == "Option '--a' refers to unknown parameter 'zzz'."


def test_unknown_conflict_name_typeerror():
    @click.command()
    @click.option("--a", conflicts_with_options=["zzz"])
    def cli(a):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == "Option '--a' refers to unknown parameter 'zzz'."


def test_unknown_name_skipped_when_resilient():
    cmd = click.Command(
        "cli", params=[click.Option(["--a"], needs_options=["zzz"])]
    )
    ctx = cmd.make_context("cli", ["--a", "1"], resilient_parsing=True)
    assert ctx.params["a"] == "1"


def test_resilient_skips_rules():
    cmd = click.Command(
        "cli", params=[click.Option(["--a"], needs_options=["b"]), click.Option(["--b"])]
    )
    ctx = cmd.make_context("cli", ["--a", "1"], resilient_parsing=True)
    assert ctx.params["a"] == "1"


def test_self_need_ok_and_self_conflict():
    @click.command()
    @click.option("--a", needs_options=["a"])
    def cli1(a):
        click.echo("ok")

    @click.command()
    @click.option("--a", conflicts_with_options=["a"])
    def cli2(a):
        pass

    assert CliRunner().invoke(cli1, ["--a", "1"]).output == "ok\n"
    result = CliRunner().invoke(cli2, ["--a", "1"])
    assert result.exit_code == 2
    assert "Option '--a' cannot be used together with '--a'." in result.output


def test_string_rejected():
    with pytest.raises(TypeError) as e:
        click.Option(["--a"], needs_options="b")
    assert str(e.value) == (
        "'needs_options' must be a sequence of parameter names, not a string."
    )
    with pytest.raises(TypeError) as e:
        click.Option(["--a"], conflicts_with_options="b")
    assert str(e.value) == (
        "'conflicts_with_options' must be a sequence of parameter names, not a string."
    )


def test_attribute_storage():
    o = click.Option(["--a"], needs_options=("x", "y", "x"), conflicts_with_options=["z"])
    assert o.needs_options == ["x", "y", "x"]
    assert o.conflicts_with_options == ["z"]
    o = click.Option(["--a"])
    assert o.needs_options == []
    assert o.conflicts_with_options == []


def test_info_dict_keys():
    o = click.Option(["--a"], needs_options=["b"], conflicts_with_options=["c"])
    info = o.to_info_dict()
    assert info["needs_options"] == ["b"]
    assert info["conflicts_with_options"] == ["c"]
    assert click.Option(["--a"]).to_info_dict()["needs_options"] == []
    assert click.Argument(["x"]).to_info_dict().get("needs_options") is None


def test_help_with_rules_exits_zero():
    result = CliRunner().invoke(_need_cli(), ["--a", "1", "--help"])
    assert result.exit_code == 0
    assert "Usage:" in result.output
    assert "requires" not in result.output


def test_required_wins_over_rules():
    @click.command()
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    @click.option("--c", required=True)
    def cli(a, b, c):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert result.exit_code == 2
    assert "Missing option '--c'" in result.output


def test_rules_before_extra_args_check():
    result = CliRunner().invoke(_need_cli(), ["--a", "1", "extra"])
    assert "Option '--a' requires '--b'." in result.output
    assert "unexpected extra" not in result.output


def test_flag_either_spelling_counts():
    @click.command()
    @click.option("--a", needs_options=["f"])
    @click.option("--f/--no-f")
    def cli(a, f):
        click.echo(f"{a}|{f}")

    result = CliRunner().invoke(cli, ["--a", "1", "--no-f"])
    assert result.exit_code == 0
    assert result.output == "1|False\n"


def test_count_not_passed_is_not_given():
    @click.command()
    @click.option("--a", needs_options=["v"])
    @click.option("-v", "--v", count=True)
    def cli(a, v):
        pass

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert result.exit_code == 2
    assert "Option '--a' requires '-v'." in result.output


def test_group_options_not_visible_to_subcommand():
    @click.group()
    @click.option("--g")
    def grp(g):
        pass

    @grp.command()
    @click.option("--s", needs_options=["g"])
    def sub(s):
        pass

    result = CliRunner().invoke(grp, ["--g", "1", "sub"])
    assert isinstance(result.exception, TypeError)


def test_group_rules_enforced():
    @click.group()
    @click.option("--a", needs_options=["b"])
    @click.option("--b")
    def grp(a, b):
        pass

    @grp.command()
    def sub():
        click.echo("sub")

    result = CliRunner().invoke(grp, ["--a", "1", "sub"])
    assert result.exit_code == 2
    assert "Option '--a' requires '--b'." in result.output


def test_unchanged_basic_options():
    @click.command()
    @click.option("--a")
    def cli(a):
        click.echo(a)

    result = CliRunner().invoke(cli, ["--a", "1"])
    assert result.exit_code == 0
    assert result.output == "1\n"
    result = CliRunner().invoke(cli, ["x"])
    assert result.exit_code == 2
    assert "unexpected extra argument" in result.output
