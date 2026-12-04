import click
import pytest
from click.testing import CliRunner


def _help(cmd, args=("--help",)):
    runner = CliRunner()
    result = runner.invoke(cmd, list(args), terminal_width=80)
    assert result.exit_code == 0, result.output
    return result.output


def _example():
    @click.command()
    @click.option("--name", help="Your name.")
    @click.option("--host", help="Host name.", help_section="Network")
    @click.option("--port", type=int, help="Port.", help_section="Network")
    @click.option("--out", help="Output file.", help_section="Output")
    def cli(**kw):
        pass

    return cli


def test_example_exact_output():
    out = _help(_example())
    expected = (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --name TEXT  Your name.\n"
        "  --help       Show this message and exit.\n"
        "\n"
        "Network:\n"
        "  --host TEXT     Host name.\n"
        "  --port INTEGER  Port.\n"
        "\n"
        "Output:\n"
        "  --out TEXT  Output file.\n"
    )
    assert out == expected


def test_attribute_default_none():
    assert click.Option(["--a"]).help_section is None


def test_attribute_trimmed():
    assert click.Option(["--a"], help_section="  Network ").help_section == "Network"


def test_decorator_keyword_sets_attribute():
    @click.command()
    @click.option("--a", help_section="X")
    def cli(a):
        pass

    opt = [p for p in cli.params if p.name == "a"][0]
    assert opt.help_section == "X"


def test_info_dict_key_present():
    info = click.Option(["--a"], help_section=" Net ").to_info_dict()
    assert info["help_section"] == "Net"


def test_info_dict_key_absent():
    assert "help_section" not in click.Option(["--a"]).to_info_dict()


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_raises_value_error(value):
    with pytest.raises(ValueError, match="'help_section' must be a non-empty string."):
        click.Option(["--a"], help_section=value)


@pytest.mark.parametrize("value", [5, True, ["a"]])
def test_wrong_type_raises_type_error(value):
    with pytest.raises(TypeError, match="'help_section' must be a string or None."):
        click.Option(["--a"], help_section=value)


def test_argument_rejects_help_section():
    with pytest.raises(TypeError):
        click.Argument(["x"], help_section="Foo")


def test_first_seen_order_and_grouping():
    @click.command()
    @click.option("--a", help_section="B")
    @click.option("--b", help_section="A")
    @click.option("--c", help_section="  B ")
    def cli(**kw):
        pass

    out = _help(cli)
    assert out.index("Options:") < out.index("B:") < out.index("A:")
    assert out.count("B:") == 1
    b_part = out[out.index("B:") : out.index("A:")]
    assert "--a" in b_part and "--c" in b_part


def test_case_sensitive_sections():
    @click.command()
    @click.option("--a", help_section="Network")
    @click.option("--b", help_section="network")
    def cli(**kw):
        pass

    out = _help(cli)
    assert "Network:\n" in out
    assert "network:\n" in out


def test_options_title_merges():
    @click.command()
    @click.option("--a", help="aa", help_section=" Options ")
    def cli(**kw):
        pass

    out = _help(cli)
    assert out.count("Options:") == 1
    assert "--a TEXT" in out
    assert "--help" in out.split("Options:")[1]


def test_hidden_section_prints_nothing():
    @click.command()
    @click.option("--a", hidden=True, help_section="Secret")
    @click.option("--b", help_section="Shown")
    def cli(**kw):
        pass

    out = _help(cli)
    assert "Secret" not in out
    assert "Shown:" in out


def test_hidden_section_takes_no_position():
    @click.command()
    @click.option("--a", hidden=True, help_section="First")
    @click.option("--b", help_section="Second")
    @click.option("--c", help_section="First")
    def cli(**kw):
        pass

    out = _help(cli)
    assert out.index("Second:") < out.index("First:")


def test_no_options_heading_when_empty():
    @click.command(add_help_option=False)
    @click.option("--a", hidden=True)
    @click.option("--b", help_section="Net")
    def cli(**kw):
        pass

    out = _help(cli, args=("--b", "x")) if False else CliRunner().invoke(
        cli, ["--help"]
    ).output
    # help option disabled, so --help is a usage error; render via get_help
    ctx = click.Context(cli, info_name="cli", terminal_width=80)
    out = cli.get_help(ctx)
    assert "Options:" not in out
    assert "Net:" in out


def test_group_commands_after_sections():
    @click.group()
    @click.option("--a", help_section="Net")
    def cli(**kw):
        pass

    @cli.command()
    def sub():
        pass

    out = _help(cli)
    assert out.index("Options:") < out.index("Net:") < out.index("Commands:")


def test_sections_not_inherited_by_subcommand():
    @click.group()
    @click.option("--a", help_section="Net")
    def cli(**kw):
        pass

    @cli.command()
    @click.option("--z", help_section="Zed")
    def sub():
        pass

    out = _help(cli, args=("sub", "--help"))
    assert "Zed:" in out
    assert "Net:" not in out


def test_alignment_independent_per_section():
    @click.command()
    @click.option("--a", help="short")
    @click.option("--very-long-option-name", help="long", help_section="S")
    def cli(**kw):
        pass

    out = _help(cli)
    assert "  --a TEXT  short\n" in out
    assert "  --very-long-option-name TEXT  long\n" in out


def test_row_details_preserved_in_section():
    @click.command()
    @click.option("--n", default=3, show_default=True, help="Count.", help_section="S")
    @click.option("--v", is_flag=True, help="Flag.", help_section="S")
    def cli(**kw):
        pass

    out = _help(cli)
    s = out.split("S:")[1]
    assert "[default: 3]" in s
    assert "--v" in s


def test_parsing_unaffected():
    @click.command()
    @click.option("--a", default="d", help_section="S")
    def cli(a):
        click.echo(a)

    r = CliRunner()
    assert r.invoke(cli, []).output == "d\n"
    assert r.invoke(cli, ["--a", "x"]).output == "x\n"


def test_no_sections_unchanged():
    @click.command()
    @click.option("--name", help="Your name.")
    def cli(**kw):
        pass

    assert _help(cli) == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --name TEXT  Your name.\n"
        "  --help       Show this message and exit.\n"
    )
