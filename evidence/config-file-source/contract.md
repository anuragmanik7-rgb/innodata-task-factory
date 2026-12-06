# Contract: `click.load_default_map`

## 1. New public names

- `click.utils.load_default_map(paths, section=None) -> dict[str, Any]`
  - `paths`: an iterable of `str` or `os.PathLike[str]` entries (a list or tuple; a generator is also accepted and consumed once, lazily, in order). A single bare `str` or `PathLike` is NOT treated as a one-element list and is not required to work.
  - `section`: `str | None`, default `None`. A dotted path such as `"tool.myapp"`.
  - Returns a new plain `dict` on each call.
- `click.load_default_map`: the same function, re-exported at the package top level (`click.load_default_map is click.utils.load_default_map`).

No other new public names, flags, decorators or attributes.

## 2. Normal behaviour

1. Candidates are examined in the given order. A candidate "exists" only if it is an existing regular file (a symlink to a regular file counts). Missing paths and directories are skipped silently. The FIRST existing file is the only one read; later files are never read, merged or validated, even if they contain invalid TOML.
2. The file is parsed as TOML (UTF-8). The result is the whole document as a dict, or, if `section` is given, the table found at that section.
3. If no candidate exists, return `{}` (also when `paths` is empty). In that case `section` is not examined.
4. An empty file (zero bytes, or only whitespace/comments) parses to an empty document and returns `{}`. Because the first existing file wins, an empty first file means later files are not consulted.
5. `section` is split on `.` and each component is looked up in turn, starting from the document root. No quoting support: `"a.b"` always means key `a` then key `b`. A section of `""` is treated like `None` (whole document).
6. If a component is missing at any level, return `{}`.
7. If the section lookup reaches a value that is not a table (for example a string, number, list, or an array of tables) at the final component, raise `click.ClickException("Config section '{section}' is not a table.")` where `{section}` is the full dotted string passed. If an intermediate component is a non-table value, the lookup likewise raises that same error (with the full dotted section string).
8. Hyphens in keys are converted to underscores in the returned dict, at every nesting level (including tables inside arrays of tables/lists of inline tables, recursively). Values are not altered. Example: `[tool.myapp]\nlog-level = "debug"\n[tool.myapp.sub-cmd]\nmax-count = 3` with `section="tool.myapp"` returns `{"log_level": "debug", "sub_cmd": {"max_count": 3}}`. Section components are matched against the ORIGINAL file keys (so `section="tool.my-app"` matches `[tool.my-app]`; `"tool.my_app"` does not match it). If conversion makes two keys in one table collide (e.g. `a-b` and `a_b`), the one appearing later in the file wins.
9. Nested tables are retained as nested dicts, so the result can be used directly as `context_settings={"default_map": load_default_map([...], "tool.myapp")}`; top-level scalar keys supply option defaults by parameter name and nested tables supply subcommand defaults.
10. `pathlib.Path` and `str` paths behave identically.

Example:
```toml
# cfg.toml
[tool.myapp]
name = "x"
```
`load_default_map(["missing.toml", "cfg.toml"], "tool.myapp")` -> `{"name": "x"}`; `load_default_map(["missing.toml"])` -> `{}`.

## 3. Errors

- Invalid TOML in the chosen file: raise `click.ClickException` with message exactly `Invalid config file '{path}': {error}`, where `{path}` is `str()` of the path as given by the caller (not resolved) and `{error}` is `str()` of the underlying TOML decode error. Exit code (when raised inside a command run through `main`) is 1, usage printed as `Error: <message>`.
- Non-table section: `Config section '{section}' is not a table.` (`ClickException`, exit code 1).
- A file that exists but cannot be decoded as UTF-8 is treated as invalid config: same `Invalid config file '{path}': {error}` format.
- Other OS errors (e.g. permission denied) are not specially handled.

## 4. Edge cases summary

- Repeated calls are independent; no caching; files re-read each time.
- Case-sensitive keys and sections.
- A section present and an empty table returns `{}`.
- Interaction with existing features: only produces a dict; command-line values, environment variables and explicit defaults continue to follow Click's normal precedence for `default_map`.
- The returned dict is a fresh structure; mutating it does not affect anything else.

## 5. Non-goals

No merging of multiple files, no searching of standard config directories, no environment-variable expansion, no support for formats other than TOML, no writing of config files, no automatic wiring into commands or a new option/decorator, no key-case normalisation beyond hyphen→underscore, no type validation against parameters, no quoted-dot section syntax, no new Context/Command attributes.

## 6. Backwards compatibility

No existing function, help text, repr, introspection output or error message changes. Existing tests must keep passing. The only additions are the new function and its top-level re-export.