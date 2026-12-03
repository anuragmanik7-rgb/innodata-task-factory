# Contract: `click.config_file_option`

## 1. New public names

| Name | Location |
|---|---|
| `config_file_option` | defined in `click/decorators.py`, re-exported as `click.config_file_option` in `src/click/__init__.py` (same `from .decorators import config_file_option as config_file_option` style as its neighbours) |

No other public names are added: no new classes, no new exceptions, no new `Context` attributes.

### Signature

```python
def config_file_option(
    *param_decls: str,
    section: str | None = None,
    **kwargs: t.Any,
) -> t.Callable[[FC], FC]
```

- It is a decorator factory with the same shape as `confirmation_option` and `help_option`. It returns a decorator that attaches one `Option` to a command or function and returns the decorated object unchanged.
- `param_decls`: option names. If none are given, the single name `"--config"` is used.
- `section`: keyword-only, default `None`.
- `kwargs`: forwarded to `click.option`. The following are defaults that the caller may override:
  - `type` is `click.Path(exists=True, dir_okay=False)`.
  - `metavar` is `"FILE"`.
  - `help` is `"Read option defaults from a JSON file."`.
  - `is_eager` is `True`.
  - `expose_value` is `False`.
- The `callback` keyword is always replaced by this feature's own callback. A caller-supplied `callback` is ignored, as `version_option` does.
- Every other `Option` keyword (`envvar`, `default`, `required`, `show_default` and so on) works as it does for any option.

## 2. Normal behaviour

The option takes a file path. The callback runs when the option has a value, whether from the command line, an `envvar`, or a `default` passed by the caller. Steps:

1. If the value is `None`, do nothing. The context is left exactly as it was, and `ctx.default_map` is not touched or created.
2. If `ctx.resilient_parsing` is true (shell completion), do nothing and read no file.
3. Read the file as UTF-8 text and parse it as JSON.
4. The top level must be a JSON object, otherwise it is an error (section 3). This check applies even when `section` is given.
5. If `section` is not `None`, the loaded map is `top[section]`.
   - If the key is absent, the loaded map is empty. This is not an error.
   - If the key is present but its value is not a JSON object (including `null`), it is an error (section 3).
6. Merge the loaded map into the context. `ctx.default_map` is set to a **new** `dict` equal to `{**existing, **loaded}`. `existing` is the previous `ctx.default_map`, or `{}` if it was `None`.
   - The merge is shallow: a top-level key from the file replaces the existing value for that key entirely, with no recursive merge of nested maps.
   - Existing keys that are not in the file are preserved.
   - The mapping object the user passed in earlier, for example via `context_settings={"default_map": ...}`, is not mutated.
   - An empty loaded map still leaves `ctx.default_map` as a dict, equal to the existing map or `{}`.

Because the option is eager (by default), its callback runs before the non-eager parameters of the same command are resolved. This applies to the file even when `--config` is declared after or on the command line after those options. File values therefore act as `default_map` entries and take part in the normal precedence. Precedence is command line, then environment variable, then `default_map`, then the option's `default`.

- Keys in the file are **parameter names** (such as `x` or `log_level`), not flag spellings, exactly as for `default_map`.
- Keys that match no parameter are ignored.
- Values are not validated by this feature. They go through the target parameter's normal type conversion. A JSON array can supply a `multiple=True` or `nargs>1` option, a JSON `true` can supply a flag, and so on.
- Values supplied this way report `ParameterSource.DEFAULT_MAP`.
- Nested subcommand maps work through the standard `default_map` mechanism. With `--config` on a group, a file `{"sub": {"x": 1}}` supplies `x=1` as the default for the option `x` of subcommand `sub`.
- If `--config` is on a subcommand, the file maps directly onto that subcommand's own parameters.
- The `--config` value is never passed to the decorated function, because `expose_value` defaults to `False`.

### Examples

```python
@click.command()
@click.config_file_option()
@click.option("--x", default="d")
def cli(x):
    click.echo(x)
```

- `cli []` prints `d`.
- With `c.json` = `{"x": "from-file"}`, `cli [--config c.json]` prints `from-file`.
- `cli [--config c.json --x cli]` prints `cli`.
- With `c.json` = `{"tool": {"x": "t"}, "x": "top"}` and `config_file_option(section="tool")`, `x` is `t`.
- With the same file and `section="other"`, `x` is `d` and the exit code is 0.
- Group case: `@click.group()` with `@click.config_file_option()`, and subcommand `sub` with `--x`. With file `{"sub": {"x": "1"}}`, `cli --config c.json sub` gives `x == "1"`.
- Existing map preserved: with `context_settings={"default_map": {"a": 1, "x": 2}}` and file `{"x": 3}`, the effective map is `{"a": 1, "x": 3}`.

Help output for a command using the default declaration contains a line of the form:

```
  --config FILE  Read option defaults from a JSON file.
```

The column alignment follows click's normal help formatting.

## 3. Errors

All errors are `click.BadParameter`, raised from the option's callback. Through `main()` or `CliRunner` they exit with code **2**. The standard rendering applies:

```
Usage: ...
Try '... --help' for help.

Error: Invalid value for '--config': <message>
```

The quoted param hint follows the option's declared names as usual (for a custom `"-c", "--cfg"` it is `'-c' / '--cfg'`). The `<message>` texts are exactly:

| Condition | Message |
|---|---|
| Top-level JSON value is not an object (array, string, number, `true`, `null`) | `Config file must contain a JSON object.` |
| Invalid JSON | `Could not parse config file: ` + the `msg` attribute of Python's standard JSON decode error. Examples: file content `{` gives `Could not parse config file: Expecting property name enclosed in double quotes`, and an empty file gives `Could not parse config file: Expecting value`. |
| File content is not valid UTF-8 | `Could not parse config file: invalid UTF-8` |
| `section` is given, present, and not an object | `Config section 'NAME' must contain a JSON object.` where `'NAME'` is `repr(section)`, e.g. `Config section 'tool' must contain a JSON object.` |
| File does not exist, or is a directory | Raised by the `Path` type, unchanged: e.g. `Invalid value for '--config': File 'x.json' does not exist.` and `File 'x' is a directory.` The callback is not reached. |

## 4. Edge cases

- **Not given:** no behaviour change. `ctx.default_map` stays as it was (including `None`), and nothing is read.
- **Repeated on the command line:** normal click behaviour applies to a repeated single-value option (the last occurrence wins), so only that one file is loaded.
- **Two different config options on one command:** callbacks apply in click's normal processing order. Each merges over the previous result, so later-processed files override earlier ones key by key.
- **`envvar`:** `config_file_option(envvar="APP_CONFIG")` loads the file named by the variable. The source of the `--config` value itself is `ENVIRONMENT`.
- **`default="path"`:** that path is loaded when the option is not given, and the `Path` existence check applies to it.
- **`required=True`:** works normally, so a missing `--config` gives the usual missing-parameter error.
- **File with `{}`:** no defaults are added and there is no error.
- **Case sensitivity:** keys and section names are matched exactly (case-sensitive).
- **Shell completion:** the callback does nothing during resilient parsing. The option itself still completes file paths like any `Path` option.
- **Interaction with other eager options (`--help`, `--version`):** nothing is guaranteed beyond click's existing eager ordering rules.
- **`to_info_dict()`:** the option appears as an ordinary option. Its `type` is the `Path` info, `is_eager` is `True`, `expose_value` is `False`, `metavar` is `"FILE"`, and the help is the default text. No new keys are introduced anywhere.

## 5. Non-goals

- No formats other than JSON (no TOML, YAML or INI).
- No deep or recursive merging of nested maps.
- No automatic discovery of config files, no search paths, and no home-directory lookup.
- No schema validation, no warnings for unknown keys, and no type checking of file values beyond what each parameter's own conversion does.
- No `--config` writing or saving.
- No environment-variable expansion inside the file.
- No changes to `Context`, `Option`, `Command`, `Group` or `ParameterSource`.
- No support for a user-supplied callback replacing the loading logic.
- No encoding option. The file is always UTF-8.

## 6. Backwards compatibility

- Everything is purely additive. No existing function, class, `to_info_dict()` output, help text, repr or error message changes for code that does not use `config_file_option`.
- `Context.default_map` handling, `click.option`, `click.Path` and the other decorators are not modified.
- The new name appears only in the new decorator's own output. It is added to `src/click/__init__.py` as a re-export.
- The change adds no new module-level import of any standard-library module. Any stdlib module it needs is imported only inside the callback when it runs.

## 7. Documentation

- `docs/options.md` gets a short section describing the decorator, the `section` argument, precedence and one example.
- `CHANGES.md` gets an entry in the topmost version section.
- The docstring of `config_file_option` carries `.. versionadded:: 8.5.1`.