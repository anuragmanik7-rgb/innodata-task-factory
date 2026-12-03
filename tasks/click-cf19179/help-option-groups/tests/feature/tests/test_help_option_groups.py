import inspect

import click
import pytest
from click.testing import CliRunner


def _help(cmd, args=("--help",)):
    result = CliRunner().invoke(cmd, list(args))
    assert result.exit_code == 0, result.output
    return result.output


def _headings(out):
    return [
        line
        for line in out.splitlines()
        if line.endswith(":")
        and not line.startswith("  ")
        and not line.startswith("Usage")
    ]


def _block(out, heading):
    lines = out.splitlines()
    idx = lines.index(heading)
    block = []
    for line in lines[idx + 1 :]:
        if not line.strip():
            break
        block.append(line)
    return block


def test_example_exact_output():
    @click.command()
    @click.option("--name", help="Your name.")
    @click.option("--host", help_section="Network options", help="Host.")
    @click.option("--port", type=int, help_section="Network options", help="Port.")
    def cli(name, host, port):
        pass

    out = _help(cli)
    assert out == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --name TEXT  Your name.\n"
        "  --help       Show this message and exit.\n"
        "\n"
        "Network options:\n"
        "  --host TEXT     Host.\n"
        "  --port INTEGER  Port.\n"
    )


def test_all_sectioned_exact_output():
    @click.command()
    @click.option("--host", help_section="Network", help="Host.")
    def cli(host):
        pass

    out = _help(cli)
    assert out == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Network:\n"
        "  --host TEXT  Host.\n"
    )


def test_attribute_stored_unchanged():
    opt = click.Option(["--a"], help_section="  Mixed Case ")
    assert opt.help_section == "  Mixed Case "
    assert click.Option(["--b"]).help_section is None


def test_signature_position():
    names = list(inspect.signature(click.Option.__init__).parameters)
    i = names.index("help_section")
    assert names[i - 1] == "deprecated"
    assert names[i + 1] == "attrs"


def test_decorator_forwards():
    @click.command()
    @click.option("--a", help_section="X")
    def cli(a):
        pass

    assert cli.params[0].help_section == "X"


def test_subclass_cls_accepts_help_section():
    class MyOpt(click.Option):
        pass

    @click.command()
    @click.option("--a", cls=MyOpt, help_section="Sec", help="hi")
    def cli(a):
        pass

    assert "Sec:" in _help(cli)


def test_empty_section_raises():
    with pytest.raises(ValueError) as exc:
        click.Option(["--a"], help_section="")
    assert str(exc.value) == "help_section must not be empty."


def test_whitespace_section_accepted():
    @click.command()
    @click.option("--a", help_section=" ", help="A.")
    def cli(a):
        pass

    out = _help(cli)
    assert "\n :\n" in out


def test_argument_rejects_help_section():
    with pytest.raises(TypeError):
        click.Argument(["x"], help_section="S")


def test_section_order_first_appearance_and_merge():
    @click.command()
    @click.option("--a", help_section="B sec", help="a")
    @click.option("--b", help_section="A sec", help="b")
    @click.option("--c", help_section="B sec", help="c")
    @click.option("--plain", help="p")
    def cli(a, b, c, plain):
        pass

    out = _help(cli)
    assert _headings(out) == ["Options:", "B sec:", "A sec:"]
    bsec = _block(out, "B sec:")
    assert len(bsec) == 2
    assert "--a" in bsec[0] and "--c" in bsec[1]
    assert len(_block(out, "A sec:")) == 1


def test_case_sensitive_names_distinct():
    @click.command()
    @click.option("--a", help_section="net", help="a")
    @click.option("--b", help_section="Net", help="b")
    def cli(a, b):
        pass

    assert _headings(_help(cli)) == ["Options:", "net:", "Net:"]


def test_section_named_options_is_separate():
    @click.command()
    @click.option("--a", help="a")
    @click.option("--b", help_section="Options", help="b")
    def cli(a, b):
        pass

    out = _help(cli)
    assert _headings(out) == ["Options:", "Options:"]
    first = out.index("Options:")
    second = out.index("Options:", first + 1)
    assert "--a" in out[first:second] and "--help" in out[first:second]
    assert "--b" in out[second:]
    assert "--b" not in out[first:second]


def test_hidden_option_does_not_affect_order():
    @click.command()
    @click.option("--h1", hidden=True, help_section="Hidden first")
    @click.option("--x", help_section="Second", help="x")
    @click.option("--y", help_section="Third", help="y")
    def cli(h1, x, y):
        pass

    out = _help(cli)
    assert "Hidden first" not in out
    assert "--h1" not in out
    assert _headings(out) == ["Options:", "Second:", "Third:"]


def test_section_with_only_hidden_omitted():
    @click.command()
    @click.option("--h1", hidden=True, help_section="Ghost")
    def cli(h1):
        pass

    out = _help(cli)
    assert "Ghost" not in out
    assert "--help" in out


def test_no_help_option_all_sectioned_no_options_section():
    @click.command(add_help_option=False)
    @click.option("--a", help_section="Only", help="a")
    def cli(a):
        pass

    help_text = cli.get_help(click.Context(cli))
    assert _headings(help_text) == ["Only:"]


def test_user_help_name_override_sectioned():
    @click.command()
    @click.option("--help", is_flag=True, help_section="Mine", help="my help")
    def cli(help):
        pass

    text = cli.get_help(click.Context(cli))
    assert "Mine:" in text
    assert "Show this message and exit." not in text


def test_per_section_column_widths():
    @click.command()
    @click.option("--a", help_section="S", help="Short.")
    @click.option("--much-longer-name", help_section="T", help="Long.")
    def cli(a, much_longer_name):
        pass

    out = _help(cli)
    assert "  --a TEXT  Short." in _block(out, "S:")
    assert "  --much-longer-name TEXT  Long." in _block(out, "T:")


def test_suffixes_in_sections():
    @click.command()
    @click.option("--a", default="x", show_default=True, help_section="S", help="A.")
    @click.option("--b", envvar="BVAR", show_envvar=True, help_section="S", help="B.")
    @click.option("--c", required=True, help_section="S", help="C.")
    def cli(a, b, c):
        pass

    block = " ".join(_block(_help(cli), "S:"))
    assert "[default: x]" in block
    assert "[env var: BVAR]" in block
    assert "[required]" in block


def test_deprecated_in_section():
    @click.command()
    @click.option("--a", deprecated=True, help_section="Old", help="A.")
    def cli(a):
        pass

    block = _block(_help(cli), "Old:")
    assert "(DEPRECATED" in " ".join(block)


def test_arguments_unaffected():
    @click.command()
    @click.argument("src", help="The source.")
    @click.option("--a", help_section="S", help="A.")
    def cli2(src, a):
        pass

    out = _help(cli2)
    assert "Positional arguments:" in out
    assert "src" not in " ".join(_block(out, "S:"))
    assert out.index("Positional arguments:") < out.index("Options:") < out.index("S:")


def test_group_commands_after_sections():
    @click.group()
    @click.option("--a", help_section="S", help="A.")
    def cli(a):
        pass

    @cli.command()
    def sub():
        pass

    out = _help(cli)
    assert out.index("Options:") < out.index("S:") < out.index("Commands:")


def test_info_dict_key_only_when_set():
    assert click.Option(["--a"], help_section="S").to_info_dict()["help_section"] == "S"
    assert "help_section" not in click.Option(["--a"]).to_info_dict()


def test_context_info_dict_includes_key():
    @click.command()
    @click.option("--a", help_section="S")
    @click.option("--b")
    def cli(a, b):
        pass

    info = click.Context(cli).to_info_dict()
    params = {p["name"]: p for p in info["command"]["params"]}
    assert params["a"]["help_section"] == "S"
    assert "help_section" not in params["b"]


def test_parsing_and_usage_unchanged():
    @click.command()
    @click.option("--a", default="d", help_section="S")
    def cli(a):
        click.echo(a)

    assert CliRunner().invoke(cli, []).output == "d\n"
    assert CliRunner().invoke(cli, ["--a", "z"]).output == "z\n"
    assert "Usage: cli [OPTIONS]" in _help(cli)


def test_no_sections_help_unchanged():
    @click.command()
    @click.option("--a", help="A.")
    @click.option("--bb", help="B.")
    def cli(a, bb):
        pass

    assert _help(cli) == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --a TEXT   A.\n"
        "  --bb TEXT  B.\n"
        "  --help     Show this message and exit.\n"
    )
