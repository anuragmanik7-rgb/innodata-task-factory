# Add `click.load_default_map` to load command defaults from a TOML config file

## Motivation

Click supports `default_map` through `context_settings`, but it leaves loading the values to the application. Many tools keep their settings in a TOML file such as `pyproject.toml` or a per-user config file, and each one ends up rewriting the same code: pick the first config file that exists, parse it, drill into a section, and convert keys like `log-level` into parameter names like `log_level`. A small shared helper would remove that boilerplate and make the results consistent across tools.

## Proposal

Add a function `click.load_default_map(paths, section=None)`, also importable as `click.utils.load_default_map` (the same object). `paths` is an iterable of `str` or `os.PathLike` entries, such as a list, tuple or generator. It is consumed once, in order. `section` is an optional dotted string such as `"tool.myapp"`, default `None`. The function returns a new plain `dict` on every call, suitable for passing straight to `context_settings={"default_map": ...}`. No other public names, options or decorators are added.

## Example

```toml
# cfg.toml
[tool.myapp]
log-level = "debug"

[tool.myapp.sub-cmd]
max-count = 3
```

```python
>>> click.load_default_map(["missing.toml", "cfg.toml"], "tool.myapp")
{'log_level': 'debug', 'sub_cmd': {'max_count': 3}}
>>> click.load_default_map(["missing.toml"])
{}
```

Typical use:

```python
@click.group(context_settings={"default_map": click.load_default_map(["myapp.toml", "pyproject.toml"], "tool.myapp")})
def cli(): ...
```

Top-level scalar keys supply option defaults by parameter name, and nested tables supply defaults for subcommands.

## Behaviour

- **Choosing a file:** Candidates are checked in the given order. A candidate counts only if it is an existing regular file (a symlink to a regular file counts). Missing paths and directories are skipped silently. Only the first existing file is read. Later files are never read, merged or validated, even if they contain invalid TOML. An empty first file (or one with only whitespace or comments) yields `{}` and later files are not consulted. `str` and `pathlib.Path` entries behave the same.
- **No file found:** If no candidate exists (including an empty `paths`), return `{}`. `section` is not examined in that case.
- **Parsing:** The file is read as UTF-8 TOML. The result is the whole document, or the table at `section` if one is given.
- **Section lookup:** `section` is split on `.` and each part is looked up in turn from the document root. There is no quoting, so `"a.b"` always means key `a` then key `b`. An empty string behaves like `None`. If any part is missing, return `{}`. A section that exists and is an empty table returns `{}`. Keys and sections are case-sensitive.
- **Non-table section:** If the lookup reaches a value that is not a table, either at the end or partway through (a string, number, list, or array of tables), raise `click.ClickException("Config section '{section}' is not a table.")`, where `{section}` is the full dotted string passed in. The exit code is 1.
- **Key conversion:** In the returned dict, hyphens in keys become underscores at every nesting level, including tables inside arrays and lists of inline tables. Values are not changed. Section parts are matched against the original file keys, so `section="tool.my-app"` matches `[tool.my-app]` and `"tool.my_app"` does not. If two keys in one table collide after conversion (for example `a-b` and `a_b`), the one that appears later in the file wins.
- **Invalid TOML:** If the chosen file is not valid TOML, or cannot be decoded as UTF-8, raise `click.ClickException` with the message `Invalid config file '{path}': {error}`. `{path}` is `str()` of the path exactly as the caller gave it (not resolved), and `{error}` is `str()` of the underlying decode error. Inside a command run through `main`, this exits with code 1 and prints `Error: <message>`. Other OS errors, such as permission denied, are not specially handled.
- **Independence:** Each call re-reads the files, with no caching. The returned dict is a fresh structure, and mutating it affects nothing else.
- **Interaction with existing features:** The function only produces a dict. Command-line values, environment variables and explicit defaults keep Click's normal precedence for `default_map`.

Out of scope: merging multiple files, searching standard config directories, environment-variable expansion, formats other than TOML, writing config files, automatic wiring into commands, key-case normalisation beyond hyphen to underscore, type validation against parameters, and quoted-dot section syntax.

## Compatibility

Code that does not use the feature behaves exactly as before. No existing function, help text, repr or error message changes, and the existing tests must keep passing.
