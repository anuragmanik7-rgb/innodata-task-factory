# Contract: `click.config_file_option`

## 1. New public names

| Name | Location |
|---|---|
| `click.config_file_option` | defined in `src/click/decorators.py`; re-exported in `src/click/__init__.py` as `from .decorators import config_file_option as config_file_option` |

No other public names are added. The callback is a private closure inside the decorator, and no new class is added.

### Signature

```python
def config_file_option(
    *param_decls: str,
    section: str | None = None,
    **kwargs: t.Any,
) -> t.Callable[[FC], FC]:
```

- It is a decorator factory. It always returns `option(*param_decls, **kwargs)`, so the returned decorator attaches an ordinary `click.Option` to a function or `Command`.
- It must be called with parentheses: `@click.config_file_option()`.
- `param_decls`: option names. If empty, they default to `("--config",)`. The parameter name is inferred by the normal rules (`--config` gives `config`; `"-c", "--config-file"` gives `config_file`).
- `section`: keyword-only. Default `None`.
- `kwargs`: forwarded to `click.option`. Defaults applied with `kwargs.setdefault`, so the caller may override them:
  - `type` = `click.Path(exists=True, dir_okay=False)` (a new instance per call; the converted value is a `str`)
  - `metavar` = `"FILE"`
  - `is_eager` = `True`
  - `expose_value` = `False`
  - `help` = `_("Read option defaults from a JSON file.")`
- `kwargs["callback"]` is always **overwritten** with the internal callback (as `version_option` does). A user-supplied `callback` is ignored.
- Other kwargs (`envvar`, `required`, `default`, `show_envvar`, `hidden`, ...) pass through to `Option` unchanged.
- Add `.. versionadded:: 8.6.0` to the docstring.

## 2. Behaviour

The internal callback has the signature `callback(ctx: Context, param: Parameter, value: str | None) -> None`.

1. If `value is None` or `ctx.resilient_parsing` is true, it returns without doing anything. Resilient parsing is used for shell completion. If the option is not given and has no default or envvar, nothing changes.
2. Otherwise it opens `value` with `encoding="utf-8"`, parses it with `json.load`, and obtains a mapping `loaded`:
   - The top-level JSON value must be an object (a Python `dict`). Otherwise it raises `BadParameter("Config file must contain a JSON object.")`.
   - If `section is None`, `loaded` is the top-level object.
   - If `section` is a string:
     - If `section` is not a key of the top-level object, `loaded = {}`. There is no error and no defaults are added.
     - If `data[section]` is a `dict`, `loaded = data[section]`.
     - Otherwise it raises `BadParameter(f"Config file section {section!r} must contain a JSON object.")`.
     - The top-level object check always happens first.
3. Merge: `ctx.default_map = {**(ctx.default_map or {}), **loaded}`.
   - A new dict is assigned. The previous dict object is not mutated.
   - The merge is shallow. A top-level key in the file replaces the same existing key wholesale. Nested dicts are not merged recursively.
   - Existing `default_map` keys not present in the file are preserved.
   - Keys are parameter names (e.g. `"my_opt"`), exactly as for `Context.default_map`. They are not option flag spellings.
   - JSON values are used as-is. `null` becomes `None`, with no special handling beyond what `default_map` already does. They go through normal type conversion of each parameter.

### Value precedence

The existing click order is unchanged: command line > environment variable > `default_map` (the file) > parameter `default`. The file only supplies `default_map` values. An environment variable therefore beats a file value, and a command-line value beats both.

### Ordering

- The option is eager, so its callback runs before the callbacks and value resolution of all non-eager parameters. This holds regardless of decorator order or where `--config` appears on the command line.
- Example: `@click.option("--name")` declared above or below `@click.config_file_option()` receives the file value.
- Ordering relative to other eager options is not guaranteed. This is not tested.
- If `--config` is given more than once, the normal single-value rule applies (last one wins) and the callback runs once.

### Groups and subcommands

- On a group, `{"sub": {"x": 1}}` supplies `x=1` as the default for option `x` of subcommand `sub`. This works through the existing `Context` child-map lookup (`default_map[info_name]`). Nothing extra is implemented.
- On a subcommand itself, the file's top level (or `section`) is that subcommand's own parameter map.

### Examples

```python
@click.command()
@click.config_file_option()
@click.option("--name", default="World")
@click.option("--count", type=int, default=1)
def hello(name, count): click.echo(f"{name} {count}")
```

With `c.json` = `{"name": "Ann", "count": 2}`:
- `[]` gives `World 1`.
- `["--config", "c.json"]` gives `Ann 2`.
- `["--config", "c.json", "--name", "Bob"]` gives `Bob 2`.

With `section="tool"` and `{"tool": {"name": "T"}, "name": "X"}`, the result is `T 1`. If `"tool"` is absent, the result is `World 1` and the exit code is 0.

`hello` has no `config` parameter in its callback kwargs, because `expose_value=False`.

## 3. Errors

All errors are `click.BadParameter` raised from the callback. Click's normal handling attaches the param hint, prints the usage line, and exits with **code 2**. The output contains the text `Error: Invalid value for '--config': <message>`.

| Case | `<message>` |
|---|---|
| Top-level JSON is a list, string, number, `true` or `null` | `Config file must contain a JSON object.` |
| Invalid JSON (`json.JSONDecodeError e`) | `Could not parse config file: ` + `e.msg` (e.g. `Could not parse config file: Expecting value`; an empty file gives this message) |
| File is not valid UTF-8 (`UnicodeDecodeError e`) | `Could not parse config file: ` + `e.reason` |
| `section` value present but not an object | `Config file section 'tool' must contain a JSON object.` (using `{section!r}`) |
| File does not exist, or is a directory | Click's normal `Path` message, e.g. `Invalid value for '--config': File 'x.json' does not exist.` The callback is not reached. |

Messages are plain English strings. Other `OSError`s (e.g. permission denied) are not caught.

## 4. Interactions

- **Help**: `--help` lists `--config FILE  Read option defaults from a JSON file.`. A custom `help=` replaces the text. A custom `metavar=` replaces `FILE`.
- **`to_info_dict()`**: an ordinary Option dict. Nothing new is added. `"is_eager": True` and `"expose_value": False` appear only on this option, via existing keys.
- **`required=True`** and **`envvar=`**: work as for any option. A value from the envvar triggers the callback.
- **`default=`** passed in kwargs: the callback runs with that path (it must exist).
- **Shell completion**: the callback is a no-op under `resilient_parsing`, and the `Path` type completes file names as usual.
- **`multiple` / other existing features**: the option is single-valued. Passing `multiple=True` is unsupported and untested.
- **Existing `ctx.default_map`** (from `Context(default_map=...)` or `context_settings`): preserved except for keys that the file overrides.

## 5. Non-goals

- No formats other than JSON (no TOML, YAML or INI).
- No deep/recursive merge of nested dicts.
- No searching for config files, no implicit default path, no `~` or env expansion beyond what `click.Path` does.
- No validation of keys against the command's parameters (unknown keys are silently ignored).
- No writing of config files.
- No new `Context` attribute and no change to `Context.lookup_default`.
- No new `ParameterSource` value (file values report `DEFAULT_MAP`).
- No translation catalog work.
- No support for a user-supplied `callback`.
- No handling of `OSError` beyond the `Path` check.

## 6. Backwards compatibility

- Nothing changes for code that does not use `config_file_option`. No existing function, `to_info_dict()` output, help text, repr or error message changes.
- `import json` is added to `decorators.py`. No existing name is renamed or removed.
- `click.__init__` gains one re-export.
- The existing test-suite must pass unchanged.

## 7. Docs and changelog

- `docs/options.md`: add a section "Defaults from a Config File" with a short example. It states the JSON format, `section`, the precedence order (command line > env > file > default), and subcommand maps.
- `CHANGES.md`: add a new top block `## Version 8.6.0` / `Unreleased` with the entry: `- Add {func}`config_file_option`, an eager option that loads a JSON file into the context's `default_map`.`