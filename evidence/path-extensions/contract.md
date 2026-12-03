# Contract: `click.Path` suffix filter

## 1. New public interface

No new top-level names are added. `click.Path` (and `click.types.Path`) accepts two new keyword arguments; both are accepted as keywords:

- `suffixes: collections.abc.Iterable[str] | None = None`
- `suffix_case_sensitive: bool = False`

New attributes on a `Path` instance:

- `Path.suffixes: tuple[str, ...] | None`. `None` when `suffixes` was not given (or was `None`), otherwise a tuple of the given strings in the given order, with original case preserved and duplicates preserved.
- `Path.suffix_case_sensitive: bool`.

The iterable is consumed exactly once at construction. Generators are fine. A bare `str` passed as `suffixes` is treated as a single suffix: `Path(suffixes='.json')` is the same as `Path(suffixes=['.json'])`.

### Validation at construction

Each suffix must be a `str` that starts with `'.'` and is longer than one character (so `'.'` alone is invalid). Otherwise `Path(...)` raises `ValueError` with exactly this message, where `{suffix!r}` is the `repr` of the first offending item:

`Invalid suffix {suffix!r}: suffixes must be strings starting with '.'.`

Example: `Path(suffixes=['json'])` raises `ValueError("Invalid suffix 'json': suffixes must be strings starting with '.'.")`.

An empty iterable (`suffixes=[]`) is treated the same as `None`: no filtering, and `Path.suffixes` is `None`.

## 2. Behaviour

The suffix check applies in `Path.convert` when the value is not the allowed dash (see below) and the filter is active.

The value is converted to text for the check (bytes are decoded with the filesystem encoding, `os.PathLike` is converted with `os.fspath`). The check uses the value as given by the user, not the `resolve_path` result.

A value matches a suffix `s` as follows:

- If `s` contains exactly one dot (e.g. `.json`), the value's final extension must equal `s`. The final extension is what `os.path.splitext` returns for the value. So `a.json` matches `.json`, and `a.tar.json` also matches `.json`.
- If `s` contains more than one dot (compound, e.g. `.tar.gz`), the value matches if the value string ends with `s` (`str.endswith`). `x.tar.gz` matches `.tar.gz`. A bare `.tar.gz` also matches, because it ends with `.tar.gz`.
- A value passes if it matches at least one suffix.
- Hidden files: `splitext('.json')` has an empty extension, so `.json` does NOT match `.json`. `.bashrc` has no extension.
- A value with no extension (e.g. `README`) fails.
- A trailing slash or empty string has no extension and fails.

Case: with `suffix_case_sensitive=False` (default), comparison is done after lower-casing (casefolding) both sides, so `A.JSON` passes `suffixes=['.json']` and `a.json` passes `suffixes=['.JSON']`. With `suffix_case_sensitive=True`, comparison is exact, so `A.JSON` fails `['.json']`.

The returned value on success is unchanged from the existing behaviour (same `path_type` coercion, `resolve_path` etc.).

### Failure

On failure, `BadParameter` (a `UsageError`, exit code 2 when run through a command) is raised via the type's normal failure mechanism, with this message:

`{name} {filename!r} must end with one of: {suffixes}.`

- `{name}` is `self.name.title()` (`File`, `Directory` or `Path`), as in the other Path messages.
- `{filename!r}` is `repr(format_filename(value))`, as in the other messages.
- `{suffixes}` is the suffixes joined by `", "`, in the given order, original case, no quotes.

Example: `Path(suffixes=['.json', '.yaml'])` with `data.txt` gives `File`-style naming per the type, e.g. `Path 'data.txt' must end with one of: .json, .yaml.` As a CLI error: `Error: Invalid value for '--cfg': Path 'data.txt' must end with one of: .json, .yaml.`

### Ordering relative to other checks

The suffix check runs before any filesystem access, i.e. before the existence check and all other checks. A non-existent file with a wrong suffix fails with the suffix message even when `exists=False`. An existing file with a good suffix then proceeds through the normal checks unchanged.

### Directories exempt

If the value refers to an existing directory (on disk, via `os.stat`), the suffix check is skipped. Thus `Path(suffixes=['.json'])` accepts an existing directory named `out`, subject to the normal `dir_okay` checks. If the path does not exist, the suffix check applies (a non-existent `out` fails). If `dir_okay=False`, the existing "is a directory" error is used for directories, not the suffix message. This exemption therefore requires a stat of the value; the suffix check for a non-directory still occurs before the existence check as described above, meaning: a value that is an existing directory is exempt, and any other value (missing, file) is checked for the suffix first.

### Dash

When `allow_dash=True`, `file_okay=True`, and the value is `-` (or `b'-'`), the suffix check is skipped and the value passes, as for other checks. If `allow_dash` is false, `-` is checked like any other value and fails (no suffix).

### Introspection

`Path.to_info_dict()` gains a key `"suffixes"`: a `list` of the suffix strings in order when the filter is active, never a tuple. The key (and no other new key such as `suffix_case_sensitive`) appears ONLY when the filter is in use (non-empty `suffixes`). Types without suffixes produce exactly the same dict as before. Example: `Path(suffixes=('.json','.yaml')).to_info_dict()['suffixes'] == ['.json', '.yaml']`.

## 3. Interactions

- `multiple=True` / `nargs`: each value is checked independently. The first failing value raises.
- `default`: defaults go through `convert` and are checked like any value.
- `envvar`: values split from envvars are checked like command-line values.
- `path_type`, `resolve_path`, `exists`: unchanged on success.
- Existing messages for exists/file/dir/readable/writable/executable are unchanged.
- `repr` and help text/metavar of `Path` are unchanged.

## 4. Non-goals

- No glob/regex patterns, no MIME-type checks.
- No shell-completion filtering.
- No changes to `click.File`.
- No change of the displayed metavar or help text.
- No normalisation of the returned path (case of the value is preserved).
- No new top-level exports.

## 5. Backwards compatibility

Code that does not pass `suffixes` behaves identically: same conversion, same messages, same `to_info_dict()` output (no new key), same `repr`, same help. Positional order of existing `Path` parameters is unchanged.
