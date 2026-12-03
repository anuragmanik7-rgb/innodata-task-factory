import pytest

import click


def make_abc(required=False, **kw):
    @click.command()
    @click.option("--a", **kw)
    @click.option("--b")
    @click.option("--c")
    @click.exclusive_options("a", "b", "c", required=required)
    def cli(a, b, c):
        click.echo("ran")

    return cli


def test_none_or_one_supplied_ok(runner):
    result = runner.invoke(make_abc(), [])
    assert result.exit_code == 0
    assert result.output == "ran\n"
    result = runner.invoke(make_abc(), ["--a", "1"])
    assert result.exit_code == 0
    assert result.output == "ran\n"


def test_two_supplied_declared_order(runner):
    result = runner.invoke(make_abc(), ["--c", "1", "--a", "1"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: '--a', '--c'." in result.output
    assert "Error:" in result.output


def test_exclusive_error_has_usage_and_hint(runner):
    result = runner.invoke(make_abc(), ["--a", "1", "--b", "2"])
    assert result.exit_code == 2
    assert "Usage: cli" in result.output
    assert "--help" in result.output
    assert "Error: Options are mutually exclusive: '--a', '--b'." in result.output


def test_required_error_has_usage_and_hint(runner):
    result = runner.invoke(make_abc(required=True), [])
    assert result.exit_code == 2
    assert "Usage: cli" in result.output
    assert "--help" in result.output
    assert (
        "Error: One of the following is required: '--a', '--b', '--c'."
        in result.output
    )


def test_exclusive_error_carries_context(runner):
    result = runner.invoke(
        make_abc(), ["--a", "1", "--b", "2"], standalone_mode=False
    )
    assert isinstance(result.exception, click.UsageError)
    assert result.exception.ctx is not None
    assert (
        result.exception.format_message()
        == "Options are mutually exclusive: '--a', '--b'."
    )


def test_required_error_carries_context(runner):
    result = runner.invoke(make_abc(required=True), [], standalone_mode=False)
    assert isinstance(result.exception, click.UsageError)
    assert result.exception.ctx is not None
    assert (
        result.exception.format_message()
        == "One of the following is required: '--a', '--b', '--c'."
    )


def test_three_supplied(runner):
    result = runner.invoke(make_abc(), ["--a", "1", "--b", "2", "--c", "3"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: '--a', '--b', '--c'." in result.output


def test_repeated_option_counts_once(runner):
    result = runner.invoke(make_abc(), ["--a", "1", "--a", "2"])
    assert result.exit_code == 0


def test_required_none_supplied_and_one_ok(runner):
    result = runner.invoke(make_abc(required=True), [])
    assert result.exit_code == 2
    assert "One of the following is required: '--a', '--b', '--c'." in result.output
    result = runner.invoke(make_abc(required=True), ["--b", "1"])
    assert result.exit_code == 0


@pytest.mark.parametrize("kw", [{"envvar": "A_VAR"}, {"default": "x"}])
def test_required_not_satisfied_by_env_or_default(runner, monkeypatch, kw):
    monkeypatch.setenv("A_VAR", "1")
    result = runner.invoke(make_abc(required=True, **kw), [])
    assert result.exit_code == 2
    assert "One of the following is required" in result.output


@pytest.mark.parametrize("kw", [{"envvar": "A_VAR"}, {"default": "x"}])
def test_env_or_default_not_supplied(runner, monkeypatch, kw):
    monkeypatch.setenv("A_VAR", "1")
    result = runner.invoke(make_abc(**kw), ["--b", "1"])
    assert result.exit_code == 0


def test_exclusive_sets_attribute_and_order():
    @click.command()
    @click.option("--a")
    @click.option("--b")
    @click.option("--c")
    @click.option("--d")
    @click.exclusive_options("a", "b", required=True)
    @click.exclusive_options("c", "d")
    def cli(a, b, c, d):
        pass

    assert cli.exclusive_sets == [
        {"names": ["c", "d"], "required": False},
        {"names": ["a", "b"], "required": True},
    ]


def test_default_empty_sets_and_info_dict():
    @click.command()
    @click.option("--a")
    def cli(a):
        pass

    assert cli.exclusive_sets == []
    ctx = click.Context(cli)
    assert "exclusive_sets" not in cli.to_info_dict(ctx)


def test_info_dict_includes_sets():
    cli = make_abc()
    ctx = click.Context(cli)
    info = cli.to_info_dict(ctx)
    assert info["exclusive_sets"] == [{"names": ["a", "b", "c"], "required": False}]


def test_group_info_dict_nested():
    @click.group()
    def grp():
        pass

    @grp.command()
    @click.option("--a")
    @click.option("--b")
    @click.exclusive_options("a", "b")
    def sub(a, b):
        pass

    info = grp.to_info_dict(click.Context(grp))
    assert info["commands"]["sub"]["exclusive_sets"] == [
        {"names": ["a", "b"], "required": False}
    ]
    assert "exclusive_sets" not in info


def test_first_violated_set_reported(runner):
    @click.command()
    @click.option("--a")
    @click.option("--b")
    @click.option("--c")
    @click.option("--d")
    @click.exclusive_options("a", "b", required=True)
    @click.exclusive_options("c", "d")
    def cli(a, b, c, d):
        pass

    result = runner.invoke(cli, ["--c", "1", "--d", "2"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: '--c', '--d'." in result.output


def test_placement_above_command(runner):
    @click.exclusive_options("a", "b")
    @click.command()
    @click.option("--a")
    @click.option("--b")
    def cli(a, b):
        pass

    assert cli.exclusive_sets == [{"names": ["a", "b"], "required": False}]
    result = runner.invoke(cli, ["--a", "1", "--b", "2"])
    assert result.exit_code == 2


def test_mixed_placement_order():
    @click.exclusive_options("c", "d")
    @click.command()
    @click.option("--a")
    @click.option("--b")
    @click.option("--c")
    @click.option("--d")
    @click.exclusive_options("a", "b")
    def cli(a, b, c, d):
        pass

    assert [s["names"] for s in cli.exclusive_sets] == [["a", "b"], ["c", "d"]]


def test_command_twice_no_duplicate():
    @click.option("--a")
    @click.option("--b")
    @click.exclusive_options("a", "b")
    def f(a, b):
        pass

    cmd = click.command()(f)
    cmd2 = click.command()(f)
    assert cmd.exclusive_sets == [{"names": ["a", "b"], "required": False}]
    assert cmd2.exclusive_sets == []


def test_group_command_carries_over(runner):
    @click.group()
    def grp():
        pass

    @grp.command()
    @click.option("--a")
    @click.option("--b")
    @click.exclusive_options("a", "b")
    def sub(a, b):
        click.echo("ran")

    result = runner.invoke(grp, ["sub", "--a", "1", "--b", "2"])
    assert result.exit_code == 2
    assert "mutually exclusive: '--a', '--b'" in result.output


def test_group_own_params_checked_before_subcommand(runner):
    @click.group()
    @click.option("--a")
    @click.option("--b")
    @click.exclusive_options("a", "b")
    def grp(a, b):
        click.echo("grp")

    @grp.command()
    def sub():
        click.echo("sub")

    result = runner.invoke(grp, ["--a", "1", "--b", "2", "sub"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: '--a', '--b'." in result.output
    lines = result.output.splitlines()
    assert "grp" not in lines
    assert "sub" not in lines


def test_argument_and_option(runner):
    @click.command()
    @click.argument("path", required=False)
    @click.option("--url")
    @click.exclusive_options("path", "url")
    def cli(path, url):
        click.echo("ran")

    assert runner.invoke(cli, ["x"]).exit_code == 0
    assert runner.invoke(cli, ["--url", "u"]).exit_code == 0
    result = runner.invoke(cli, ["x", "--url", "u"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: 'PATH', '--url'." in result.output


def test_label_first_spelling(runner):
    @click.command()
    @click.option("-a", "--aa")
    @click.option("--on/--off")
    @click.exclusive_options("aa", "on")
    def cli(aa, on):
        pass

    result = runner.invoke(cli, ["-a", "1", "--off"])
    assert result.exit_code == 2
    assert "'-a', '--on'" in result.output


def test_name_is_identifier(runner):
    @click.command()
    @click.option("--input-file")
    @click.option("--b")
    @click.exclusive_options("input_file", "b")
    def cli(input_file, b):
        pass

    result = runner.invoke(cli, ["--input-file", "x", "--b", "y"])
    assert result.exit_code == 2
    assert "'--input-file', '--b'" in result.output


def test_too_few_names():
    with pytest.raises(TypeError, match="requires at least two names"):
        click.exclusive_options("a")
    with pytest.raises(TypeError) as ei:
        click.exclusive_options()
    assert str(ei.value) == "exclusive_options() requires at least two names."


def test_duplicate_name():
    with pytest.raises(TypeError) as ei:
        click.exclusive_options("a", "b", "a")
    assert str(ei.value) == "exclusive_options() got a duplicate name: 'a'."


def test_unknown_name_at_parse_time(runner):
    @click.command()
    @click.option("--a")
    @click.exclusive_options("a", "x", "y")
    def cli(a):
        pass

    result = runner.invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == "Unknown parameter 'x' in exclusive_options."


def test_unknown_name_precedes_violation(runner):
    @click.command()
    @click.option("--a")
    @click.option("--b")
    @click.exclusive_options("a", "b")
    @click.exclusive_options("a", "zz")
    def cli(a, b):
        pass

    result = runner.invoke(cli, ["--a", "1", "--b", "2"])
    assert isinstance(result.exception, TypeError)


def test_case_sensitive(runner):
    @click.command()
    @click.option("--a")
    @click.option("--b")
    @click.exclusive_options("A", "b")
    def cli(a, b):
        pass

    result = runner.invoke(cli, [])
    assert isinstance(result.exception, TypeError)


def test_help_wins(runner):
    result = runner.invoke(make_abc(), ["--a", "1", "--b", "2", "--help"])
    assert result.exit_code == 0
    assert "Usage:" in result.output


def test_missing_parameter_takes_precedence(runner):
    @click.command()
    @click.option("--a")
    @click.option("--b")
    @click.option("--r", required=True)
    @click.exclusive_options("a", "b")
    def cli(a, b, r):
        pass

    result = runner.invoke(cli, ["--a", "1", "--b", "2"])
    assert result.exit_code == 2
    assert "--r" in result.output
    assert "mutually exclusive" not in result.output


def test_precedes_extra_argument(runner):
    result = runner.invoke(make_abc(), ["--a", "1", "--b", "2", "extra"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: '--a', '--b'." in result.output
    assert "unexpected extra" not in result.output


def test_resilient_parsing_skips():
    cli = make_abc(required=True)
    ctx = cli.make_context("cli", ["--a", "1", "--b", "2"], resilient_parsing=True)
    assert ctx.params["a"] == "1"
    ctx = cli.make_context("cli", [], resilient_parsing=True)
    assert ctx is not None


def test_unchanged_regular_command(runner):
    @click.command()
    @click.option("--a")
    def cli(a):
        click.echo(f"a={a}")

    result = runner.invoke(cli, ["--a", "1"])
    assert result.output == "a=1\n"
    result = runner.invoke(cli, ["--a", "1", "x"])
    assert result.exit_code == 2
    assert "Got unexpected extra argument (x)" in result.output
