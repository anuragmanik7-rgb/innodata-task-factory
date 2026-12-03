# Contract: `complete_from_mapping`

## 1. New public name

One new public function is added in module `click.shell_completion`:

```python
def complete_from_mapping(
    mapping: Mapping[str, str | None],
    case_sensitive: bool = True,
    sort: bool = True,
) -> Callable[[Context, Parameter, str], list[CompletionItem]]
```

- `mapping` is a positional-or-keyword argument. `case_sensitive` and `sort` are positional-or-keyword with the defaults shown.
- It is importable as `from click.shell_completion import complete_from_mapping`.
- It is NOT re-exported from `click/__init__.py`, so `click.complete_from_mapping` does not exist (accessing it raises `AttributeError`).
- It returns a callable usable directly as the `shell_complete=` argument of `click.option` and `click.argument`. The callable takes `(ctx, param, incomplete)` and returns a `list` of `CompletionItem`.

## 2. Behaviour of the returned callable

Given `incomplete` (a `str`), the callable returns one `CompletionItem` per mapping key that matches.

- **Matching, case-sensitive (the default):** a key matches if `key.startswith(incomplete)`.
- **Matching, `case_sensitive=False`:** a key matches if `key.casefold().startswith(incomplete.casefold())`. The returned item's value is the key exactly as stored in the mapping, not case-altered.
- **Item contents:** `item.value` is the key, `item.type == "plain"`, and `item.help` is the mapping's value for that key. If that value is `None`, `item.help is None`. An empty string `""` is passed through unchanged as help (`item.help == ""`).
- **Ordering:**
  - `sort=True` (the default) orders the matches by key using plain Python string ordering, i.e. code-point order, so uppercase sorts before lowercase. Ordering is by key, not by casefolded key, even when `case_sensitive=False`.
  - `sort=False` orders the matches by the mapping's iteration order at call time.
- **Empty `incomplete`:** every key matches, so all keys are returned, ordered as above.
- **No match:** an empty list `[]` is returned.
- **Late reads:** the mapping is read each time the callable is called. The callable does not copy it at build time, so keys added, removed or changed after building are reflected in later calls.
- The `ctx` and `param` arguments are ignored. Tests may pass `None` for both.

Example:

```python
m = {"beta": "second", "alpha": "first", "Apple": None}
f = complete_from_mapping(m)
[(i.value, i.help) for i in f(None, None, "a")]   # [("alpha", "first")]
[i.value for i in f(None, None, "")]              # ["Apple", "alpha", "beta"]
f2 = complete_from_mapping(m, case_sensitive=False)
[i.value for i in f2(None, None, "A")]            # ["Apple", "alpha"]
f3 = complete_from_mapping(m, sort=False)
[i.value for i in f3(None, None, "")]             # ["beta", "alpha", "Apple"]
m["ant"] = "x"
[i.value for i in f(None, None, "an")]            # ["ant"]
```

## 3. Errors

- At build time, i.e. when `complete_from_mapping(...)` is called, every key currently in `mapping` is checked. If any key is not an instance of `str`, `TypeError` is raised with exactly this message: `complete_from_mapping keys must be str, got <typename>`. `<typename>` is `type(key).__name__` of the first offending key in iteration order. For example, a key `1` gives `complete_from_mapping keys must be str, got int`.
- Keys added after build time are not checked. At call time, a non-`str` key is simply skipped, so the callable never raises because of one.
- No usage message or exit code is introduced.

## 4. Edge cases and interactions

- An empty mapping is valid and always yields `[]`.
- End-to-end, with `@click.option("--x", shell_complete=complete_from_mapping({...}))`, `ShellComplete.get_completions(args=["--x"], incomplete="a")` returns the matching items. The same holds for an `Argument`.
- Bash, Zsh, Fish and PowerShell format the items with their existing formatters, so help appears wherever the shell format already supports it. Zsh shows the help, and an item with `None` help uses the existing `_` placeholder.
- The callable is not a `Choice` and does not validate the value at parse time. Parsing is unaffected.
- A string `incomplete` containing regex or glob characters is treated literally.

## 5. Non-goals

- No fuzzy or substring matching.
- No caching.
- No support for non-`str` keys.
- No async or lazy mappings.
- No new CLI flag, no new shell, no change to `CompletionItem`.
- No re-export from `click`.
- No limit on the number of results.

## 6. Backwards compatibility

Nothing existing changes. `CompletionItem`, `ShellComplete`, the completion scripts, the help output, the `__init__` exports and all error messages stay as they are. The only addition is the new function, plus docs and a changelog entry.
