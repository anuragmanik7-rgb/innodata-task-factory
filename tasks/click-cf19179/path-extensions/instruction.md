# Add a `suffixes` filter to `click.Path`

## Motivation

`click.Path` can check that a path exists, is a file or a directory, and is readable or writable. It cannot check that a file has an expected extension. Commands that take a config file or an archive must validate the extension by hand in a callback, and each project words the error differently. A built-in check would give users a consistent, early usage error (exit code 2) when they pass `data.txt` where only `.json` or `.yaml` is meaningful.

## Proposal

`click.Path` (also `click.types.Path`) accepts two new keyword arguments: `suffixes`, an iterable of strings (default `None`), and `suffix_case_sensitive`, a bool (default `False`). When `suffixes` is given, a value must end with one of them.

Instances gain `Path.suffixes` (a tuple in the given order, with original case and duplicates kept, or `None` when no filter is in use) and `Path.suffix_case_sensitive`. The iterable is consumed once, so generators work. A bare `str` counts as one suffix, so `suffixes='.json'` equals `suffixes=['.json']`. An empty iterable is the same as `None`.

```python
@click.command()
@click.option("--cfg", type=click.Path(suffixes=[".json", ".yaml"]))
def main(cfg):
    click.echo(cfg)
```

```
$ prog --cfg data.txt
Usage: prog [OPTIONS]
Try 'prog --help' for help.

Error: Invalid value for '--cfg': Path 'data.txt' must end with one of: .json, .yaml.
```

## Behaviour

- **Construction:** each suffix must be a `str` starting with `.` and longer than one character. Otherwise `ValueError` is raised with `Invalid suffix 'json': suffixes must be strings starting with '.'.`, where the quoted part is the `repr` of the first offending item.
- **Matching:** a suffix with one dot (`.json`) matches when the value's final extension, as `os.path.splitext` reports it, equals it, so `a.tar.json` matches. A suffix with several dots (`.tar.gz`) matches when the value string ends with it, so a bare `.tar.gz` matches. A value passes if any suffix matches. Values with no extension fail: `README`, `.bashrc`, a hidden file named `.json`, an empty string, a trailing slash.
- **Case:** comparison ignores case on both sides by default; with `suffix_case_sensitive=True` it is exact. The returned value keeps its original case.
- **Input:** bytes are decoded with the filesystem encoding and path-like objects use `os.fspath`. The check uses the value as given, not the `resolve_path` result.
- **Failure:** `BadParameter` (exit code 2 on the command line) with `{name} {filename!r} must end with one of: {suffixes}.`. The name is the type's usual title-cased name (`File`, `Directory` or `Path`), the filename is formatted as in the other Path messages, and suffixes are joined with `", "` in the given order, original case, no quotes.
- **Ordering:** the suffix check comes before the existence check and the other checks, so a missing file with a wrong suffix gets the suffix message even with `exists=False`. A value with a good suffix then goes through the normal checks unchanged.
- **Special values:** an existing directory is exempt from the suffix check (the usual `dir_okay` rules still apply, so with `dir_okay=False` the existing "is a directory" error appears instead); a missing path is checked. With `allow_dash=True` and `file_okay=True`, `-` or `b'-'` passes; otherwise `-` fails like any value.
- **Interactions:** with `multiple=True` or `nargs`, each value is checked independently and the first failure raises. Defaults and environment variable values are checked like command-line values.
- **Introspection:** `to_info_dict()` gains a `"suffixes"` key holding a `list` of the suffixes in order, only when the filter is active, and no other new key. Without suffixes the dict is unchanged.
- **Out of scope:** `click.File`, shell completion, metavar, help text and `repr` are unchanged, and no pattern or MIME matching is added.

## Compatibility

Code that does not pass `suffixes` behaves exactly as before, including the positional order of existing `Path` parameters. Existing tests must keep passing.
