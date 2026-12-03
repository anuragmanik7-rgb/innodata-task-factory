import click
import pytest
from click.testing import CliRunner


def make_cli():
    @click.group()
    def cli():
        pass

    @cli.command()
    def init():
        """Create a repo."""

    @cli.command(category="Admin")
    def purge():
        """Delete data."""

    @cli.command(category="Admin")
    def audit():
        """Show log."""

    @cli.command(category="Extras", hidden=True)
    def secret():
        pass

    return cli


def help_of(cmd):
    result = CliRunner().invoke(cmd, ["--help"])
    assert result.exit_code == 0
    return result.output


def test_example_exact_output():
    out = help_of(make_cli())
    expected = (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  init  Create a repo.\n"
        "\n"
        "Admin:\n"
        "  audit  Show log.\n"
        "  purge  Delete data.\n"
    )
    assert out == expected


def test_default_category_is_none():
    assert click.Command("x").category is None
    assert click.Group("g").category is None


def test_category_attribute_set():
    assert click.Command("x", category="Admin").category == "Admin"
    assert click.Group("g", category="G").category == "G"
    assert click.CommandCollection("c", category="C").category == "C"


def test_empty_category_raises():
    with pytest.raises(ValueError) as ei:
        click.Command("x", category="")
    assert str(ei.value) == "category must not be empty."


def test_empty_category_raises_via_group_and_decorator():
    with pytest.raises(ValueError, match="category must not be empty."):
        click.Group("g", category="")
    with pytest.raises(ValueError, match="category must not be empty."):
        click.command(category="")(lambda: None)


@pytest.mark.parametrize("cat", [" ", "  Admin ", "admin"])
def test_other_strings_accepted_verbatim(cat):
    assert click.Command("x", category=cat).category == cat


def test_hidden_only_category_no_heading():
    out = help_of(make_cli())
    assert "Extras" not in out
    assert "secret" not in out


def test_only_categorised_no_commands_heading():
    @click.group()
    def cli():
        pass

    @cli.command(category="Admin")
    def a():
        pass

    out = help_of(cli)
    assert "Admin:" in out
    assert "Commands:" not in out


def test_first_appearance_order():
    class G(click.Group):
        def list_commands(self, ctx):
            return ["zeta", "alpha"]

    g = G("g")
    g.add_command(click.Command("zeta", category="B", help="z"))
    g.add_command(click.Command("alpha", category="A", help="a"))
    out = help_of(g)
    assert out.index("B:") < out.index("A:")


def test_first_appearance_groups_interleaved():
    class G(click.Group):
        def list_commands(self, ctx):
            return ["c1", "d1", "c2", "u"]

    g = G("g")
    g.add_command(click.Command("c1", category="X", help="one"))
    g.add_command(click.Command("d1", category="Y", help="two"))
    g.add_command(click.Command("c2", category="X", help="three"))
    g.add_command(click.Command("u", help="uu"))
    out = help_of(g)
    assert out.index("Commands:") < out.index("X:") < out.index("Y:")
    x = out[out.index("X:") : out.index("Y:")]
    assert x.index("c1") < x.index("c2")
    assert "d1" not in x


def test_case_sensitive_categories():
    g = click.Group("g")
    g.add_command(click.Command("a", category="Admin", help="A"))
    g.add_command(click.Command("b", category="admin", help="B"))
    out = help_of(g)
    assert "Admin:" in out
    assert "admin:" in out


def test_category_named_commands_not_merged():
    g = click.Group("g")
    g.add_command(click.Command("plain", help="P"))
    g.add_command(click.Command("zed", category="Commands", help="Z"))
    out = help_of(g)
    assert out.count("Commands:") == 2
    first = out.index("Commands:")
    second = out.index("Commands:", first + 1)
    assert "plain" in out[first:second]
    assert "zed" not in out[first:second]
    assert "zed" in out[second:]


def test_sections_align_independently():
    g = click.Group("g")
    g.add_command(click.Command("a", help="short"))
    g.add_command(click.Command("longername", category="Cat", help="desc"))
    out = help_of(g)
    assert "  a  short\n" in out
    assert "  longername  desc\n" in out
    assert "\n\nCat:\n" in out


def test_deprecated_in_own_category():
    g = click.Group("g")
    g.add_command(click.Command("old", category="Legacy", help="x", deprecated=True))
    out = help_of(g)
    assert "Legacy:" in out
    assert "(DEPRECATED)" in out


def test_command_collection_uses_command_category():
    g1 = click.Group("g1", category="Ignored")
    g1.add_command(click.Command("one", category="Tools", help="1"))
    g1.add_command(click.Command("two", help="2"))
    c = click.CommandCollection("c", sources=[g1])
    out = help_of(c)
    assert "Tools:" in out
    assert "Ignored" not in out
    assert out.index("Commands:") < out.index("Tools:")


def test_subgroup_category_via_decorator():
    @click.group()
    def cli():
        pass

    @cli.group(category="Sub")
    def sg():
        pass

    assert sg.category == "Sub"
    assert "Sub:" in help_of(cli)


def test_reassign_category_honoured():
    g = click.Group("g")
    c = click.Command("a", help="A")
    g.add_command(c)
    assert "Admin:" not in help_of(g)
    c.category = "Admin"
    assert "Admin:" in help_of(g)


def test_info_dict_category():
    cli = make_cli()
    ctx = click.Context(cli)
    info = cli.to_info_dict(ctx)
    assert info["commands"]["purge"]["category"] == "Admin"
    assert "category" not in info["commands"]["init"]
    assert "category" not in info


def test_info_dict_group_category():
    g = click.Group("g", category="Top")
    info = g.to_info_dict(click.Context(g))
    assert info["category"] == "Top"


def test_own_help_unaffected_and_repr():
    c = click.Command("x", category="Admin", help="Hello")
    out = help_of(c)
    assert "Admin" not in out
    assert repr(c) == "<Command x>"


def test_no_category_unchanged_output():
    g = click.Group("g")
    g.add_command(click.Command("a", help="A"))
    g.add_command(click.Command("b", help="B"))
    out = help_of(g)
    assert out.endswith("Commands:\n  a  A\n  b  B\n")


def test_invocation_unchanged():
    @click.group()
    def cli():
        pass

    @cli.command(category="Admin")
    def go():
        click.echo("went")

    result = CliRunner().invoke(cli, ["go"])
    assert result.exit_code == 0
    assert result.output == "went\n"


def _limit_probe(cmds):
    limits = []
    widths = []

    class Rec(click.Command):
        def get_short_help_str(self, limit=45):
            limits.append(limit)
            return super().get_short_help_str(limit)

    class G(click.Group):
        def format_commands(self, ctx, formatter):
            widths.append(formatter.width)
            super().format_commands(ctx, formatter)

    g = G("g")
    for name, cat in cmds:
        g.add_command(Rec(name, category=cat, help="h"))
    help_of(g)
    return limits, widths


def test_limit_uses_longest_name_across_sections():
    limits, widths = _limit_probe([("a", None), ("longername", "Cat")])
    assert limits
    assert all(l == widths[0] - 6 - 10 for l in limits)


def test_limit_no_categories():
    limits, widths = _limit_probe([("ab", None), ("abcde", None)])
    assert set(limits) == {widths[0] - 6 - 5}


def test_limit_longest_name_in_first_category_section():
    limits, widths = _limit_probe([("x", None), ("mid", "C1"), ("verylongname", "C2")])
    assert limits
    assert all(l == widths[0] - 6 - 12 for l in limits)
