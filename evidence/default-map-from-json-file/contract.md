# `click.config_file_option`: load `default_map` from a JSON file

## 1. New public names

| Name | Location | Signature |
|---|---|---|
| `config_file_option` | defined in `src/click/decorators.py`, re-exported in `src/click/__init__.py` as `from .decorators import config_file_option as config_file_option` | `def config_file_option(*param_decls: str, section: str | None = None, **kwargs: t.Any) -> t.Callable[[FC], FC]` |

- `section` is keyword-only, because it follows `*param_decls`.
- There are no other new public names. Helpers must be private (underscore-prefixed) or local closures.
- The decorator has a `.. versionadded:: 8.5.1` docstring note, and `config_file_option` is added to the `__init__.py` imports in alphabetical order, after `command` and before `confirmation_option`.

## 2. Behaviour

`config_file_option(*param_decls, section=None, **kwargs)` builds an `Option` through `option(*param_decls, **kwargs)`, the same way `version_option` and `help_option` do.

- If `param_decls` is empty, it uses `("--config",)`.
- Defaults are applied with `kwargs.setdefault`, so callers may override them:
  - `type` = `Path(exists=True, dir_okay=False)`, which is `click.Path` and yields a `str`
  - `metavar` = `"FILE"`
  - `help` = `"Read option defaults from a JSON file."` (wrapped in `_()`)
  - `is_eager` = `True`
  - `expose_value` = `False`
- `kwargs["callback"]` is always set to the internal callback, as `version_option` does. A user-supplied `callback` is not supported.
- All other kwargs, such as `envvar`, `required` and `hidden`, pass through to `Option`.

### Callback `(ctx, param, value)`

1. If `value is None` (the option was not given), return. Nothing changes.
2. If `ctx.resilient_parsing` is true, return. This covers shell completion, where the file is not read.
3. Open `value` and read it with `encoding="utf-8"`, then parse it with `json.load` / `json.loads`.
4. If parsing raises `json.JSONDecodeError`, raise `BadParameter(f"Could not parse config file: {error.msg}", ctx=ctx, param=param)`.
   - `error.msg` is the decoder's short message only, e.g. `Expecting value`, without line and column.
   - An empty file is therefore `Could not parse config file: Expecting value`.
5. If a `UnicodeDecodeError` is raised, raise `BadParameter(f"Could not parse config file: {error.reason}", ctx=ctx, param=param)`.
6. If the parsed top level is not a `dict`, raise `BadParameter("Config file must contain a JSON object.", ctx=ctx, param=param)`. Lists, strings, numbers, `null` and booleans all fail this check. It runs before any section lookup.
7. If `section is not None`:
   - If `section` is not a key of the data, the file contributes an empty map.
   - Otherwise `data = data[section]`. If that value is not a `dict`, raise `BadParameter("Config file section must contain a JSON object.", ctx=ctx, param=param)`.
   - The lookup is exact (case-sensitive) and one level only. There are no dotted paths.
8. Merge the map into the context with `merged = dict(ctx.default_map or {}); merged.update(data); ctx.default_map = merged`.
   - The merge is shallow.
   - File keys replace existing keys of the same name, including nested dict values, which are replaced wholesale rather than deep-merged.
   - Existing keys not in the file are preserved.
   - `ctx.default_map` is assigned a new dict rather than mutated in place.
   - With a missing section, nothing is merged and `ctx.default_map` is left as it was.

The usual rendering of a `BadParameter` is a usage-error exit with code 2:

```
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--config': Config file must contain a JSON object.
```

The `Invalid value for '--config': ` prefix is click's existing formatting. The `--config` there is the option name actually used, so a custom decl shows that name instead.

Tests should assert on the message substrings and on `exit_code == 2`.

### Examples

```python
@click.command()
@click.config_file_option()
@click.option("--name", default="x")
@click.option("--count", type=int, default=1)
def cli(name, count):
    click.echo(f"{name} {count}")
```

- No `--config`: the output is `x 1`.
- File `{"name": "bob", "count": 3}` with `--config f.json`: the output is `bob 3`.
- The same file with `--config f.json --name amy`: the output is `amy 3`. The command line beats the file.
- `--name amy --config f.json` gives the same result. The option is eager, so the file is applied before the other options resolve, whatever their order on the command line and in the declaration.
- Subcommands, with the decorator on the group:
  - The file `{"sub": {"x": 1}}` supplies the default for option `x` of subcommand `sub`.
  - The group's `Context` default_map is set while the group's arguments are parsed.
  - Click already derives the child context's `default_map` from `parent.default_map[info_name]`.
  - The decorator relies on this existing mechanism and adds nothing for it.
- With `section="tool"` and the file `{"tool": {"name": "z"}, "name": "ignored"}`, `name` defaults to `z`.
- With `section="tool"` and the file `{}`, there is no error and no defaults.

### Other cases

- A nonexistent file gives click's standard `Path` error, e.g. `Invalid value for '--config': File 'nope.json' does not exist.`, with exit code 2.
- A directory gives click's standard `File '...' is a directory.` error.
- The `--config` value is not passed to the command callback (`expose_value=False`).
- `--help` shows a line like `--config FILE  Read option defaults from a JSON file.`
- `Option.to_info_dict()` for this option reports `is_eager: True`, `metavar: "FILE"`, `name: "config"`, `opts: ["--config"]` and `type` as the `Path` type's info.

## 3. Edge cases

- **Repeated `--config`:** click's normal "last value wins" applies for a non-`multiple` option, so only the last file is read.
- **`envvar`:** `config_file_option(envvar="APP_CONFIG")` works through the normal `Option` mechanism, and the callback sees the path.
- **Custom decls:** `config_file_option("-c", "--cfg")` works, and the parameter name is derived normally.
- **Existing `default_map`:** a `Context(default_map=...)` or `context_settings={"default_map": ...}` is merged as described in step 8.
- **Value precedence:** file values are `default_map` entries, so they rank in the existing order command line > environment variable > default_map > option `default`. An option with an `envvar` that is set takes its environment value over the file. `ctx.get_parameter_source(name)` reports `ParameterSource.DEFAULT_MAP` for values that came from the file.
- **File keys with no matching option:** they are silently ignored (default click behaviour).
- **Key names:** keys must match parameter names (Python identifiers with underscores, e.g. `dry_run`).
- **Value conversion:** values go through normal type conversion, e.g. a JSON list works for `multiple=True`.
- **JSON `null` values:** the behaviour is whatever click does for `None` in `default_map`. Tests must not assert on it.
- **Resilient parsing:** during `resilient_parsing` the file is not read and no error is raised.

## 4. Non-goals

- No formats other than JSON (no TOML, YAML or INI).
- No deep merging, no dotted section paths, and no multiple files.
- No automatic default config path discovery.
- No `auto_envvar` handling.
- No schema validation of keys, and no warning on unknown keys.
- No file-reading or parse error handling beyond the two cases above, and no use of the file during shell completion.
- No change to `Context` or `Option` classes, and no new `Context` attributes or parameters.

## 5. Backwards compatibility

- Nothing changes for code that does not use `config_file_option`.
- `Context.default_map`, `lookup_default`, `option`, `version_option`, `help_option` and `confirmation_option` behave exactly as before.
- No new warnings are emitted. The test environment treats warnings as errors.

## 6. Docs and changelog

- `docs/options.md` gets a new section "Config File Option" with an example and the semantics above. It sits after "Values from Environment Variables" or near the value-sources discussion, and includes a `versionadded` note.
- `CHANGES.md` gets a bullet at the top of the topmost unreleased/current version list: ``Add {func}`config_file_option`, which reads a JSON file into the context's `default_map`.``
