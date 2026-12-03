import click
import pytest
from click.testing import CliRunner


def _make_cli():
    @click.group()
    @click.option("--verbose", is_flag=True)
    def cli(verbose):
        pass

    return cli


@pytest.mark.parametrize(
    ("args", "expected"),
    [(["--verbose", "sub"], "v=True\n"), (["sub"], "v=False\n")],
)
def test_ancestor_param_basic(args, expected):
    cli = _make_cli()

    @cli.command()
    @click.pass_ancestor_param("verbose")
    def sub(verbose):
        click.echo(f"v={verbose}")

    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0
    assert result.output == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [(["--verbose", "sub2"], "cli:True\n"), (["sub2"], "cli:False\n")],
)
def test_parent_context_basic(args, expected):
    cli = _make_cli()

    @cli.command()
    @click.pass_parent_context
    def sub2(parent):
        click.echo(parent.command.name + ":" + str(parent.params["verbose"]))

    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0
    assert result.output == expected


def _three_levels(root_x, mid_x):
    @click.group()
    @click.option("--x", default=root_x)
    def root(x):
        pass

    if mid_x is None:

        @root.group()
        def mid():
            pass

    else:

        @root.group()
        @click.option("--x", default=mid_x)
        def mid(x):
            pass

    @mid.command()
    @click.pass_parent_context
    @click.pass_ancestor_param("x")
    def leaf(x, parent):
        click.echo(f"{parent.command.name} {x}")

    return root


def test_three_levels_parent_context_is_mid():
    @click.group()
    def root():
        pass

    @root.group()
    def mid():
        pass

    @mid.command()
    @click.pass_parent_context
    def leaf(parent):
        click.echo(parent.command.name)

    result = CliRunner().invoke(root, ["mid", "leaf"])
    assert result.exit_code == 0
    assert result.output == "mid\n"


def test_nearest_ancestor_wins():
    root = _three_levels("r", "m")
    result = CliRunner().invoke(root, ["mid", "leaf"])
    assert result.exit_code == 0
    assert result.output == "mid m\n"


def test_only_root_defines_param():
    @click.group()
    @click.option("--x", default="r")
    def root(x):
        pass

    @root.group()
    def mid():
        pass

    @mid.command()
    @click.pass_ancestor_param("x")
    def leaf(x):
        click.echo(x)

    result = CliRunner().invoke(root, ["mid", "leaf"])
    assert result.exit_code == 0
    assert result.output == "r\n"


def test_stack_option_below():
    cli = _make_cli()

    @cli.command()
    @click.pass_ancestor_param("verbose")
    @click.option("--count", type=int, default=1)
    def sub(verbose, count):
        click.echo(f"{verbose} {count}")

    result = CliRunner().invoke(cli, ["--verbose", "sub", "--count", "3"])
    assert result.exit_code == 0
    assert result.output == "True 3\n"


def test_stack_option_above():
    cli = _make_cli()

    @cli.command()
    @click.option("--count", type=int, default=1)
    @click.pass_ancestor_param("verbose")
    def sub(verbose, count):
        click.echo(f"{verbose} {count}")

    result = CliRunner().invoke(cli, ["sub", "--count", "4"])
    assert result.exit_code == 0
    assert result.output == "False 4\n"


def test_wrapper_keeps_name_and_doc():
    def f(ctx):
        """Doc here."""

    def g(v):
        """Other doc."""

    w1 = click.pass_parent_context(f)
    w2 = click.pass_ancestor_param("v")(g)
    assert w1.__name__ == "f"
    assert w1.__doc__ == "Doc here."
    assert w2.__name__ == "g"
    assert w2.__doc__ == "Other doc."


def test_parent_context_error_in_root():
    @click.command()
    @click.pass_parent_context
    def cli(parent):
        click.echo("unreachable")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 1
    assert type(result.exception) is RuntimeError
    assert str(result.exception) == "Context has no parent."


def test_ancestor_param_error_when_missing():
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.pass_ancestor_param("verbose")
    def sub(verbose):
        click.echo("unreachable")

    result = CliRunner().invoke(cli, ["sub"])
    assert result.exit_code == 1
    assert type(result.exception) is RuntimeError
    assert str(result.exception) == "No ancestor context has parameter 'verbose'."


def test_root_command_default_and_error():
    @click.command()
    @click.pass_ancestor_param("a", default=5)
    def withdef(a):
        click.echo(a)

    @click.command()
    @click.pass_ancestor_param("a")
    def nodef(a):
        click.echo(a)

    r = CliRunner().invoke(withdef, [])
    assert r.exit_code == 0
    assert r.output == "5\n"
    r = CliRunner().invoke(nodef, [])
    assert r.exit_code == 1
    assert str(r.exception) == "No ancestor context has parameter 'a'."


def test_default_none_is_honored():
    @click.command()
    @click.pass_ancestor_param("a", default=None)
    def cmd(a):
        click.echo(repr(a))

    r = CliRunner().invoke(cmd, [])
    assert r.exit_code == 0
    assert r.output == "None\n"


@pytest.mark.parametrize("value", [None, 0, "", False])
def test_found_value_not_replaced_by_default(value):
    got = []

    @click.pass_ancestor_param("a", default=99)
    def f(a):
        got.append(a)

    parent = click.Context(click.Command("p"))
    parent.params["a"] = value
    child = click.Context(click.Command("c"), parent=parent)
    with child:
        f()
    assert got == [value]
    assert got[0] is value


def test_expose_value_false_not_found():
    @click.group()
    @click.option("--flag", is_flag=True, expose_value=False)
    def cli():
        pass

    @cli.command()
    @click.pass_ancestor_param("flag", default="dflt")
    def sub(flag):
        click.echo(flag)

    @cli.command()
    @click.pass_ancestor_param("flag")
    def sub2(flag):
        click.echo(flag)

    r = CliRunner().invoke(cli, ["--flag", "sub"])
    assert r.output == "dflt\n"
    r = CliRunner().invoke(cli, ["--flag", "sub2"])
    assert r.exit_code == 1
    assert str(r.exception) == "No ancestor context has parameter 'flag'."


def test_names_match_python_param_names_exactly():
    @click.group()
    @click.option("--dry-run", is_flag=True)
    def cli(dry_run):
        pass

    @cli.command()
    @click.pass_ancestor_param("dry_run")
    def good(v):
        click.echo(f"good {v}")

    @cli.command()
    @click.pass_ancestor_param("dry-run", default="no")
    def dashed(v):
        click.echo(f"dashed {v}")

    @cli.command()
    @click.pass_ancestor_param("DRY_RUN", default="no")
    def upper(v):
        click.echo(f"upper {v}")

    r = CliRunner().invoke(cli, ["--dry-run", "good"])
    assert r.output == "good True\n"
    r = CliRunner().invoke(cli, ["--dry-run", "dashed"])
    assert r.output == "dashed no\n"
    r = CliRunner().invoke(cli, ["--dry-run", "upper"])
    assert r.output == "upper no\n"


def test_empty_name_never_matches():
    cli = _make_cli()

    @cli.command()
    @click.pass_ancestor_param("", default="d")
    def sub(v):
        click.echo(v)

    @cli.command()
    @click.pass_ancestor_param("")
    def sub2(v):
        click.echo(v)

    r = CliRunner().invoke(cli, ["sub"])
    assert r.output == "d\n"
    r = CliRunner().invoke(cli, ["sub2"])
    assert r.exit_code == 1
    assert str(r.exception) == "No ancestor context has parameter ''."


def test_multiple_option_and_envvar():
    @click.group()
    @click.option("--tag", multiple=True)
    @click.option("--level", envvar="MY_LEVEL_X", default="1")
    def cli(tag, level):
        pass

    @cli.command()
    @click.pass_ancestor_param("tag")
    @click.pass_ancestor_param("level")
    def sub(level, tag):
        click.echo(f"{tag!r} {level}")

    r = CliRunner(env={"MY_LEVEL_X": "7"}).invoke(cli, ["--tag", "a", "--tag", "b", "sub"])
    assert r.exit_code == 0, r.output
    assert r.output == "('a', 'b') 7\n"


def test_current_context_not_searched():
    cli = _make_cli()

    @cli.command()
    @click.option("--own", default="o")
    @click.pass_ancestor_param("own", default="fallback")
    def sub(anc, own):
        click.echo(f"{anc} {own}")

    r = CliRunner().invoke(cli, ["sub"])
    assert r.exit_code == 0
    assert r.output == "fallback o\n"


def test_direct_call_errors_propagate():
    @click.pass_parent_context
    def f(parent):
        pass

    @click.pass_ancestor_param("zzz")
    def g(v):
        pass

    ctx = click.Context(click.Command("x"))
    with ctx:
        with pytest.raises(RuntimeError, match="Context has no parent."):
            f()
        with pytest.raises(RuntimeError, match="No ancestor context has parameter 'zzz'."):
            g()


def test_stacked_with_pass_obj():
    cli = _make_cli()

    @cli.command()
    @click.pass_obj
    @click.pass_ancestor_param("verbose")
    def sub(verbose, obj):
        click.echo(f"{verbose} {obj}")

    r = CliRunner().invoke(cli, ["--verbose", "sub"], obj="OBJ")
    assert r.exit_code == 0, r.output
    assert r.output == "True OBJ\n"


def test_help_unchanged_by_decorators():
    @click.command()
    @click.option("--n", type=int)
    def plain(n):
        """Doc."""

    @click.command()
    @click.pass_ancestor_param("q", default=1)
    @click.option("--n", type=int)
    def decorated(q, n):
        """Doc."""

    a = [p["name"] for p in plain.to_info_dict(click.Context(plain))["params"]]
    b = [p["name"] for p in decorated.to_info_dict(click.Context(decorated))["params"]]
    assert a == b
    ra = CliRunner().invoke(plain, ["--help"]).output
    rb = CliRunner().invoke(decorated, ["--help"]).output
    assert ra.replace("plain", "X") == rb.replace("decorated", "X")


def test_existing_pass_obj_unchanged():
    @click.command()
    @click.pass_obj
    def cmd(obj):
        click.echo(obj)

    r = CliRunner().invoke(cmd, [], obj="hi")
    assert r.output == "hi\n"
