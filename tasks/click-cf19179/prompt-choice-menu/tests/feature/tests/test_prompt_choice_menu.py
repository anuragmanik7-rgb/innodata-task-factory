import pytest

import click
from click.testing import CliRunner


def run(items, inp, text="Pick", **kw):
    box = {}

    @click.command()
    def cli():
        box["v"] = click.prompt_menu(text, items, **kw)

    r = CliRunner().invoke(cli, [], input=inp)
    return box.get("v"), r


def test_same_object_and_export():
    from click import prompt_menu

    assert prompt_menu is click.prompt_menu
    assert click.prompt_menu is click.termui.prompt_menu


def test_default_example_output():
    v, r = run(["red", "green"], "\n", default="green")
    assert v == "green"
    assert r.exit_code == 0
    assert r.output == "Pick\n  1) red\n  2) green\nChoice [2]: \n"


def test_default_err_false_goes_to_stdout():
    v, r = run(["red", "green"], "9\n2\n")
    assert v == "green"
    assert "Pick\n  1) red\n  2) green\n" in r.stdout
    assert "Error: invalid selection\n" in r.stdout
    assert "Choice: " in r.stdout
    assert r.stderr == ""


def test_no_default_prompt_and_number():
    v, r = run(["red", "green"], "1\n")
    assert v == "red"
    assert r.output == "Pick\n  1) red\n  2) green\nChoice: 1\n"


def test_prompt_suffix():
    v, r = run(["red", "green"], "2\n", prompt_suffix=" > ")
    assert v == "green"
    assert "Choice > " in r.output


def test_name_case_insensitive_original_casing():
    v, _ = run(["red", "green"], "GREEN\n")
    assert v == "green"
    v, _ = run(["Red", "Green"], "red\n")
    assert v == "Red"


def test_whitespace_stripped():
    v, _ = run(["red", "green"], "  2  \n")
    assert v == "green"
    v, _ = run(["red", "green"], "  GreEn \n")
    assert v == "green"


def test_invalid_then_valid():
    v, r = run(["red", "green"], "5\n1\n")
    assert v == "red"
    assert r.output.count("Error: invalid selection\n") == 1
    assert r.output.count("Pick\n") == 1
    assert r.output.count("Choice: ") == 2


@pytest.mark.parametrize("bad", ["0", "+1", "-1", "1.0", "\u0663", "re", "redd", "3"])
def test_invalid_entries(bad):
    v, r = run(["red", "green"], bad + "\n2\n")
    assert v == "green"
    assert r.output.count("Error: invalid selection") == 1


def test_leading_zeros():
    v, _ = run(["red", "green"], "02\n")
    assert v == "green"


def test_number_precedence_over_name():
    v, _ = run(["2", "1"], "2\n")
    assert v == "1"


def test_out_of_range_number_falls_to_name():
    v, r = run(["10", "x"], "10\n")
    assert v == "10"
    assert "Error: invalid selection" not in r.output
    v, _ = run(["0", "x"], "0\n")
    assert v == "0"


def test_empty_without_default_reprompts_silently():
    v, r = run(["red", "green"], "\n   \n1\n")
    assert v == "red"
    assert "Error" not in r.output
    assert r.output.count("Choice: ") == 3


def test_duplicates():
    v, _ = run(["a", "a", "b"], "a\n")
    assert v == "a"
    v, r = run(["a", "a", "b"], "2\n")
    assert v == "a"
    assert r.exit_code == 0


def test_default_number_is_first_match():
    v, r = run(["a", "b", "b"], "\n", default="b")
    assert v == "b"
    assert "Choice [2]: " in r.output


def test_single_item():
    v, _ = run(["only"], "1\n")
    assert v == "only"
    v, _ = run(["only"], "ONLY\n")
    assert v == "only"


def test_casefold_semantics():
    v, _ = run(["Stra\u00dfe", "x"], "STRASSE\n")
    assert v == "Stra\u00dfe"


def test_empty_text_line():
    v, r = run(["a"], "1\n", text="")
    assert v == "a"
    assert r.output.startswith("\n  1) a\nChoice: ")


def test_positional_args():
    box = {}

    @click.command()
    def cli():
        box["v"] = click.prompt_menu("T", ["a", "b"], "b", False, " $ ")

    r = CliRunner().invoke(cli, [], input="\n")
    assert box["v"] == "b"
    assert r.output == "T\n  1) a\n  2) b\nChoice [2] $ \n"


def test_err_true_all_to_stderr():
    box = {}

    @click.command()
    def cli():
        box["v"] = click.prompt_menu("Pick", ["red", "green"], err=True)

    r = CliRunner().invoke(cli, [], input="9\n2\n")
    assert box["v"] == "green"
    assert "Pick" not in r.stdout
    assert "1) red" not in r.stdout
    assert "Error: invalid selection" not in r.stdout
    assert "Choice" not in r.stdout
    assert "Pick\n  1) red\n  2) green\n" in r.stderr
    assert "Error: invalid selection\n" in r.stderr
    assert "Choice: " in r.stderr


def test_empty_items_error():
    with pytest.raises(ValueError, match="items must not be empty"):
        click.prompt_menu("x", [])


def test_default_not_in_items():
    with pytest.raises(ValueError, match="default must be one of items"):
        click.prompt_menu("x", ["a", "b"], default="A")


def test_empty_items_wins_over_default():
    with pytest.raises(ValueError, match="items must not be empty"):
        click.prompt_menu("x", [], default="a")


def test_validation_before_output(capsys):
    with pytest.raises(ValueError):
        click.prompt_menu("x", ["a"], default="z")
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_eof_aborts():
    v, r = run(["a", "b"], "")
    assert v is None
    assert r.exit_code == 1
    assert "Aborted!" in r.output


def test_eof_after_invalid_aborts():
    _, r = run(["a", "b"], "zzz\n")
    assert r.exit_code == 1
    assert "Aborted!" in r.output


def test_guard_prompt_unchanged():
    @click.command()
    def cli():
        click.echo(click.prompt("Name", default="bob"))

    r = CliRunner().invoke(cli, [], input="\n")
    assert r.output == "Name [bob]: \nbob\n"
