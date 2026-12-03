import os

import click
import pytest
from click.testing import CliRunner


def conv(t, value):
    return t.convert(value, None, None)


def test_attributes_default():
    p = click.Path()
    assert p.suffixes is None
    assert p.suffix_case_sensitive is False


def test_attributes_given():
    p = click.Path(suffixes=[".JSON", ".json", ".JSON"], suffix_case_sensitive=True)
    assert p.suffixes == (".JSON", ".json", ".JSON")
    assert isinstance(p.suffixes, tuple)
    assert p.suffix_case_sensitive is True


def test_suffixes_none_and_empty():
    assert click.Path(suffixes=None).suffixes is None
    assert click.Path(suffixes=[]).suffixes is None
    assert conv(click.Path(suffixes=[]), "whatever") == "whatever"


def test_generator_consumed():
    p = click.Path(suffixes=(s for s in [".a", ".b"]))
    assert p.suffixes == (".a", ".b")


def test_bare_string_single_suffix():
    p = click.Path(suffixes=".json")
    assert p.suffixes == (".json",)
    assert conv(p, "a.json") == "a.json"
    with pytest.raises(click.BadParameter):
        conv(p, "a.yaml")


@pytest.mark.parametrize("bad", ["json", ".", "", 5, None])
def test_invalid_suffix(bad):
    with pytest.raises(ValueError) as ei:
        click.Path(suffixes=[bad])
    assert str(ei.value) == (
        f"Invalid suffix {bad!r}: suffixes must be strings starting with '.'."
    )


def test_invalid_suffix_first_offender():
    with pytest.raises(ValueError) as ei:
        click.Path(suffixes=[".ok", "bad", "worse"])
    assert str(ei.value) == (
        "Invalid suffix 'bad': suffixes must be strings starting with '.'."
    )


@pytest.mark.parametrize("value", ["a.json", "a.tar.json", "dir/x.json"])
def test_single_dot_match(value):
    assert conv(click.Path(suffixes=[".json"]), value) == value


@pytest.mark.parametrize(
    "value", [".json", ".bashrc", "README", "dir/", "", "a.jsonx", "a.json.bak"]
)
def test_single_dot_no_match(value):
    with pytest.raises(click.BadParameter):
        conv(click.Path(suffixes=[".json"]), value)


@pytest.mark.parametrize("value", ["x.tar.gz", ".tar.gz", "a.b.tar.gz"])
def test_compound_match(value):
    assert conv(click.Path(suffixes=[".tar.gz"]), value) == value


@pytest.mark.parametrize("value", ["x.gz", "x.tar", "x.tar.gz.bak"])
def test_compound_no_match(value):
    with pytest.raises(click.BadParameter):
        conv(click.Path(suffixes=[".tar.gz"]), value)


def test_multiple_suffixes_any():
    p = click.Path(suffixes=[".json", ".tar.gz"])
    assert conv(p, "a.tar.gz") == "a.tar.gz"
    assert conv(p, "b.json") == "b.json"


def test_case_insensitive_default():
    assert conv(click.Path(suffixes=[".json"]), "A.JSON") == "A.JSON"
    assert conv(click.Path(suffixes=[".JSON"]), "a.json") == "a.json"
    assert conv(click.Path(suffixes=[".TAR.GZ"]), "a.tar.gz") == "a.tar.gz"


def test_case_insensitive_compound_value_upper():
    assert conv(click.Path(suffixes=[".tar.gz"]), "A.TAR.GZ") == "A.TAR.GZ"
    assert conv(click.Path(suffixes=[".tar.gz"]), "A.Tar.Gz") == "A.Tar.Gz"
    assert conv(click.Path(suffixes=[".tar.gz"]), b"A.TAR.GZ") == b"A.TAR.GZ"


def test_case_sensitive_compound():
    p = click.Path(suffixes=[".tar.gz"], suffix_case_sensitive=True)
    assert conv(p, "a.tar.gz") == "a.tar.gz"
    with pytest.raises(click.BadParameter):
        conv(p, "A.TAR.GZ")
    p = click.Path(suffixes=[".TAR.GZ"], suffix_case_sensitive=True)
    with pytest.raises(click.BadParameter):
        conv(p, "a.tar.gz")


def test_case_sensitive():
    p = click.Path(suffixes=[".json"], suffix_case_sensitive=True)
    assert conv(p, "a.json") == "a.json"
    with pytest.raises(click.BadParameter):
        conv(p, "A.JSON")


def test_failure_message():
    p = click.Path(suffixes=[".JSON", ".yaml"])
    with pytest.raises(click.BadParameter) as ei:
        conv(p, "data.txt")
    assert ei.value.message == "Path 'data.txt' must end with one of: .JSON, .yaml."


def test_failure_message_names():
    with pytest.raises(click.BadParameter) as ei:
        conv(click.Path(suffixes=[".a"], dir_okay=False), "x.b")
    assert ei.value.message == "File 'x.b' must end with one of: .a."
    with pytest.raises(click.BadParameter) as ei:
        conv(click.Path(suffixes=[".a"], file_okay=False), "x.b")
    assert ei.value.message == "Directory 'x.b' must end with one of: .a."


def test_bytes_and_pathlike(tmp_path):
    p = click.Path(suffixes=[".json"])
    assert conv(p, b"a.json") == b"a.json"
    with pytest.raises(click.BadParameter):
        conv(p, b"a.txt")
    pl = tmp_path / "a.json"
    assert conv(p, pl) == pl
    with pytest.raises(click.BadParameter):
        conv(p, tmp_path / "a.txt")


def test_checked_before_existence(tmp_path):
    f = tmp_path / "data.txt"
    f.write_text("x")
    p = click.Path(suffixes=[".json"], exists=True)
    with pytest.raises(click.BadParameter) as ei:
        conv(p, str(tmp_path / "missing.txt"))
    assert "must end with one of: .json." in ei.value.message
    with pytest.raises(click.BadParameter) as ei:
        conv(p, str(f))
    assert "must end with one of: .json." in ei.value.message
    with pytest.raises(click.BadParameter) as ei:
        conv(click.Path(suffixes=[".json"]), str(tmp_path / "nofile.txt"))
    assert "must end with" in ei.value.message


def test_existing_file_wrong_suffix_no_exists_flag(tmp_path):
    f = tmp_path / "data.txt"
    f.write_text("x")
    with pytest.raises(click.BadParameter) as ei:
        conv(click.Path(suffixes=[".json"]), str(f))
    assert "must end with one of: .json." in ei.value.message


def test_good_suffix_then_normal_checks(tmp_path):
    p = click.Path(suffixes=[".json"], exists=True)
    with pytest.raises(click.BadParameter) as ei:
        conv(p, str(tmp_path / "missing.json"))
    assert "does not exist" in ei.value.message
    f = tmp_path / "ok.json"
    f.write_text("{}")
    assert conv(p, str(f)) == str(f)


def test_existing_directory_exempt(tmp_path):
    d = tmp_path / "out"
    d.mkdir()
    p = click.Path(suffixes=[".json"])
    assert conv(p, str(d)) == str(d)
    assert conv(p, d) == d
    assert conv(p, os.fsencode(str(d))) == os.fsencode(str(d))
    with pytest.raises(click.BadParameter) as ei:
        conv(p, str(tmp_path / "nothere"))
    assert "must end with one of: .json." in ei.value.message


def test_directory_with_dir_okay_false(tmp_path):
    d = tmp_path / "out"
    d.mkdir()
    p = click.Path(suffixes=[".json"], dir_okay=False)
    with pytest.raises(click.BadParameter) as ei:
        conv(p, str(d))
    assert "is a directory" in ei.value.message
    assert "must end with" not in ei.value.message


@pytest.mark.parametrize("dash", ["-", b"-"])
def test_dash_allowed(dash):
    p = click.Path(suffixes=[".json"], allow_dash=True)
    assert conv(p, dash) == dash


def test_dash_not_allowed():
    with pytest.raises(click.BadParameter) as ei:
        conv(click.Path(suffixes=[".json"]), "-")
    assert ei.value.message == "Path '-' must end with one of: .json."


def test_cli_error_and_exit_code():
    @click.command()
    @click.option("--cfg", type=click.Path(suffixes=[".json", ".yaml"]))
    def cmd(cfg):
        click.echo(cfg)

    r = CliRunner().invoke(cmd, ["--cfg", "data.txt"])
    assert r.exit_code == 2
    assert (
        "Error: Invalid value for '--cfg': Path 'data.txt' must end with one of: "
        ".json, .yaml." in r.output
    )
    r = CliRunner().invoke(cmd, ["--cfg", "data.yaml"])
    assert r.exit_code == 0
    assert r.output == "data.yaml\n"


def test_cli_argument_error():
    @click.command()
    @click.argument("src", type=click.Path(suffixes=[".json"]))
    def cmd(src):
        click.echo(src)

    r = CliRunner().invoke(cmd, ["x.txt"])
    assert r.exit_code == 2
    assert (
        "Invalid value for 'SRC': Path 'x.txt' must end with one of: .json."
        in r.output
    )


def test_multiple_first_failing():
    @click.command()
    @click.argument("files", nargs=-1, type=click.Path(suffixes=[".json"]))
    def cmd(files):
        click.echo(",".join(files))

    r = CliRunner().invoke(cmd, ["a.json", "b.json"])
    assert r.exit_code == 0
    r = CliRunner().invoke(cmd, ["a.json", "b.txt", "c.md"])
    assert r.exit_code == 2
    assert "'b.txt'" in r.output
    assert "'c.md'" not in r.output


def test_default_and_envvar_checked():
    @click.command()
    @click.option(
        "--cfg", envvar="MYCFG", default="d.txt", type=click.Path(suffixes=[".json"])
    )
    def cmd(cfg):
        click.echo(cfg)

    r = CliRunner().invoke(cmd, [])
    assert r.exit_code == 2
    assert "'d.txt' must end with one of: .json." in r.output
    r = CliRunner().invoke(cmd, [], env={"MYCFG": "e.json"})
    assert r.exit_code == 0
    assert r.output == "e.json\n"
    r = CliRunner().invoke(cmd, [], env={"MYCFG": "e.md"})
    assert r.exit_code == 2


def test_to_info_dict_with_suffixes():
    d = click.Path(suffixes=(".json", ".yaml")).to_info_dict()
    assert d["suffixes"] == [".json", ".yaml"]
    assert isinstance(d["suffixes"], list)
    assert "suffix_case_sensitive" not in d


def test_to_info_dict_without_suffixes():
    assert "suffixes" not in click.Path().to_info_dict()
    assert "suffixes" not in click.Path(suffixes=[]).to_info_dict()
    assert "suffix_case_sensitive" not in click.Path(
        suffix_case_sensitive=True
    ).to_info_dict()


def test_unchanged_behaviour(tmp_path):
    p = click.Path(exists=True)
    with pytest.raises(click.BadParameter) as ei:
        conv(p, str(tmp_path / "nope"))
    assert "does not exist" in ei.value.message
    assert conv(click.Path(), "anything.txt") == "anything.txt"
    assert conv(click.Path(path_type=bytes), "a.b") == b"a.b"


def test_resolve_path_unchanged(tmp_path):
    f = tmp_path / "a.json"
    f.write_text("{}")
    p = click.Path(suffixes=[".json"], resolve_path=True)
    assert conv(p, str(f)) == os.path.realpath(str(f))
