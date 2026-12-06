import os

import pytest

import click
from click.testing import CliRunner


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_top_level_reexport():
    assert click.load_default_map is click.utils.load_default_map


def test_basic_example(tmp_path):
    cfg = write(tmp_path / "cfg.toml", '[tool.myapp]\nname = "x"\n')
    missing = tmp_path / "missing.toml"
    assert click.load_default_map([str(missing), str(cfg)], "tool.myapp") == {
        "name": "x"
    }
    assert click.load_default_map([str(missing)]) == {}


def test_empty_paths_and_section_not_examined(tmp_path):
    assert click.load_default_map([]) == {}
    assert click.load_default_map([], "a.b") == {}
    assert click.load_default_map([tmp_path / "nope.toml"], "a.b") == {}


def test_directory_skipped(tmp_path):
    d = tmp_path / "dir"
    d.mkdir()
    cfg = write(tmp_path / "c.toml", "a = 1\n")
    assert click.load_default_map([d, cfg]) == {"a": 1}


def test_first_existing_wins_later_not_read(tmp_path):
    first = write(tmp_path / "a.toml", "x = 1\n")
    bad = write(tmp_path / "b.toml", "this is [[ not toml")
    assert click.load_default_map([tmp_path / "none", first, bad]) == {"x": 1}


def test_empty_first_file_stops_search(tmp_path):
    empty = write(tmp_path / "e.toml", "")
    other = write(tmp_path / "o.toml", "x = 1\n")
    assert click.load_default_map([empty, other]) == {}
    comment = write(tmp_path / "c.toml", "# only a comment\n\n")
    assert click.load_default_map([comment, other]) == {}


def test_symlink_to_file(tmp_path):
    real = write(tmp_path / "real.toml", "x = 2\n")
    link = tmp_path / "link.toml"
    os.symlink(real, link)
    assert click.load_default_map([link]) == {"x": 2}


def test_generator_and_tuple(tmp_path):
    cfg = write(tmp_path / "c.toml", "x = 3\n")
    assert click.load_default_map(p for p in [tmp_path / "n", cfg]) == {"x": 3}
    assert click.load_default_map((cfg,)) == {"x": 3}


def test_str_and_path_identical(tmp_path):
    cfg = write(tmp_path / "c.toml", "[s]\nk = 1\n")
    assert click.load_default_map([cfg], "s") == click.load_default_map(
        [str(cfg)], "s"
    )


def test_hyphen_conversion_example(tmp_path):
    cfg = write(
        tmp_path / "c.toml",
        '[tool.myapp]\nlog-level = "debug"\n[tool.myapp.sub-cmd]\nmax-count = 3\n',
    )
    assert click.load_default_map([cfg], "tool.myapp") == {
        "log_level": "debug",
        "sub_cmd": {"max_count": 3},
    }


def test_hyphen_whole_document(tmp_path):
    cfg = write(
        tmp_path / "c.toml",
        "top-key = 1\n[sub-table]\ninner-key = 2\n[sub-table.deep-er]\nx-y = 3\n",
    )
    result = click.load_default_map([cfg])
    assert result == {
        "top_key": 1,
        "sub_table": {"inner_key": 2, "deep_er": {"x_y": 3}},
    }
    assert type(result) is dict
    assert type(result["sub_table"]) is dict


def test_hyphen_with_empty_section_string(tmp_path):
    cfg = write(tmp_path / "c.toml", "a-b = 1\n[c-d]\ne-f = 2\n")
    expected = {"a_b": 1, "c_d": {"e_f": 2}}
    assert click.load_default_map([cfg], "") == expected
    assert click.load_default_map([cfg], None) == expected


def test_hyphen_section_nested_dicts_are_dicts(tmp_path):
    cfg = write(tmp_path / "c.toml", "[s]\na-b = 1\n[s.n-t]\nc-d = 2\n")
    result = click.load_default_map([cfg], "s")
    assert result == {"a_b": 1, "n_t": {"c_d": 2}}
    assert type(result) is dict
    assert type(result["n_t"]) is dict


def test_hyphen_in_arrays_of_tables(tmp_path):
    cfg = write(
        tmp_path / "c.toml",
        "[[items-x]]\nkey-a = 1\n[[items-x]]\nkey-b = [{in-ner = 2}]\n"
        "vals = [1, 2]\n",
    )
    assert click.load_default_map([cfg]) == {
        "items_x": [{"key_a": 1}, {"key_b": [{"in_ner": 2}], "vals": [1, 2]}]
    }


def test_values_not_altered(tmp_path):
    cfg = write(tmp_path / "c.toml", 'a-b = "x-y"\n')
    assert click.load_default_map([cfg]) == {"a_b": "x-y"}


def test_section_matches_original_keys(tmp_path):
    cfg = write(tmp_path / "c.toml", "[tool.my-app]\nv = 1\n")
    assert click.load_default_map([cfg], "tool.my-app") == {"v": 1}
    assert click.load_default_map([cfg], "tool.my_app") == {}


def test_collision_later_wins(tmp_path):
    cfg = write(tmp_path / "c.toml", "a-b = 1\na_b = 2\n")
    assert click.load_default_map([cfg]) == {"a_b": 2}
    cfg2 = write(tmp_path / "d.toml", "a_b = 1\na-b = 2\n")
    assert click.load_default_map([cfg2]) == {"a_b": 2}


def test_missing_component_and_case_sensitive(tmp_path):
    cfg = write(tmp_path / "c.toml", "[Tool.app]\nv = 1\n")
    assert click.load_default_map([cfg], "tool.app") == {}
    assert click.load_default_map([cfg], "Tool.nope") == {}
    assert click.load_default_map([cfg], "Tool.app") == {"v": 1}


def test_empty_section_string_is_whole_doc(tmp_path):
    cfg = write(tmp_path / "c.toml", "a = 1\n")
    assert click.load_default_map([cfg], "") == {"a": 1}
    assert click.load_default_map([cfg], None) == {"a": 1}


def test_empty_table_section(tmp_path):
    cfg = write(tmp_path / "c.toml", "[tool.x]\n")
    assert click.load_default_map([cfg], "tool.x") == {}


@pytest.mark.parametrize(
    "text",
    [
        'tool = { x = "s" }\n',
        "tool = { x = 5 }\n",
        "tool = { x = [1, 2] }\n",
        "[[tool.x]]\na = 1\n",
    ],
)
def test_final_non_table(tmp_path, text):
    cfg = write(tmp_path / "c.toml", text)
    with pytest.raises(click.ClickException) as ei:
        click.load_default_map([cfg], "tool.x")
    assert ei.value.message == "Config section 'tool.x' is not a table."


def test_intermediate_non_table(tmp_path):
    cfg = write(tmp_path / "c.toml", "[tool]\nx = 1\n")
    with pytest.raises(click.ClickException) as ei:
        click.load_default_map([cfg], "tool.x.y")
    assert ei.value.message == "Config section 'tool.x.y' is not a table."


def test_invalid_toml_message(tmp_path):
    import tomllib

    bad = write(tmp_path / "bad.toml", "a = = 1\n")
    try:
        tomllib.loads("a = = 1\n")
    except tomllib.TOMLDecodeError as e:
        err = str(e)
    with pytest.raises(click.ClickException) as ei:
        click.load_default_map([str(bad)])
    assert ei.value.message == f"Invalid config file '{bad}': {err}"


def test_invalid_utf8(tmp_path):
    bad = tmp_path / "b.toml"
    bad.write_bytes(b"a = '\xff\xfe'\n")
    with pytest.raises(click.ClickException) as ei:
        click.load_default_map([bad])
    assert ei.value.message.startswith(f"Invalid config file '{bad}': ")


def test_no_caching_and_fresh_dict(tmp_path):
    cfg = write(tmp_path / "c.toml", "a = 1\n")
    r1 = click.load_default_map([cfg])
    r1["a"] = 99
    assert click.load_default_map([cfg]) == {"a": 1}
    write(cfg, "a = 2\n")
    r2 = click.load_default_map([cfg])
    assert r2 == {"a": 2}
    assert r2 is not click.load_default_map([cfg])
    assert type(r2) is dict


def _build_cli(dm):
    @click.group(context_settings={"default_map": dm})
    def cli():
        pass

    @cli.command()
    @click.option("--log-level", default="info")
    @click.option("--name", default="n")
    def sub(log_level, name):
        click.echo(f"{log_level}|{name}")

    return cli


def test_default_map_integration_and_precedence(tmp_path):
    cfg = write(
        tmp_path / "c.toml",
        '[tool.app.sub]\nlog-level = "debug"\nname = "cfg"\n',
    )
    cli = _build_cli(click.load_default_map([cfg], "tool.app"))
    r = CliRunner().invoke(cli, ["sub"])
    assert r.output == "debug|cfg\n"
    r = CliRunner().invoke(cli, ["sub", "--name", "cli"])
    assert r.output == "debug|cli\n"


def test_error_exit_code_in_command(tmp_path):
    bad = write(tmp_path / "bad.toml", "a = = 1\n")

    @click.command()
    def cmd():
        click.load_default_map([bad])

    r = CliRunner().invoke(cmd, [])
    assert r.exit_code == 1
    assert r.output.startswith(f"Error: Invalid config file '{bad}': ")


def test_non_table_exit_code(tmp_path):
    cfg = write(tmp_path / "c.toml", "x = 1\n")

    @click.command()
    def cmd():
        click.load_default_map([cfg], "x")

    r = CliRunner().invoke(cmd, [])
    assert r.exit_code == 1
    assert "Error: Config section 'x' is not a table." in r.output


def test_existing_behaviour_unchanged():
    @click.command()
    @click.option("--n", default="a")
    def cmd(n):
        click.echo(n)

    r = CliRunner().invoke(cmd, [], default_map={"n": "z"})
    assert r.output == "z\n"
    r = CliRunner().invoke(cmd, [])
    assert r.output == "a\n"
