# Contract: `allow_prefix` for `click.Choice`

## 1. New public names

- Keyword argument `allow_prefix: bool = False` on `click.types.Choice.__init__` (also `click.Choice`). The full signature is `Choice(choices, case_sensitive=True, allow_prefix=False)`. It is accepted as a keyword (passing it positionally as third argument also works but tests use the keyword).
- Instance attribute `Choice.allow_prefix: bool`, set to the value passed (coerced with `bool()` is not required; store as given).
- New key `"allow_prefix"` in `Choice.to_info_dict()` (see section 6). The `ChoiceInfoDict` typed dict gains the field `allow_prefix: bool`.

No new modules, classes, functions, decorators or command-line flags. No new export in `src/click/__init__.py`.

## 2. Behaviour

With `allow_prefix=False` (default), `Choice` behaves exactly as before.

With `allow_prefix=True`, conversion of a value proceeds as follows. Matching is done on the *normalized* forms of the choices (the values produced by `normalize_choice`, i.e. `token_normalize_func` applied and, if `case_sensitive=False`, casefolded) compared with the normalized input.

1. **Exact match wins.** If the normalized input equals the normalized form of a choice, that choice is returned, even if it is also a prefix of other choices. Example: `Choice(["app", "apple"], allow_prefix=True)` converts `"app"` to `"app"`.
2. **Unique prefix.** Otherwise, if the normalized input is a proper prefix (`str.startswith`) of exactly one choice's normalized form, the original choice object is returned. Example: `Choice(["verbose", "quiet"], allow_prefix=True)` converts `"ver"` to `"verbose"`.
3. **Ambiguous prefix.** If it is a prefix of two or more choices, conversion fails with `click.BadParameter` (via `fail`), message:
   `'s' is ambiguous; it matches: silent, slow.`
   Format: `{value!r} is ambiguous; it matches: {names}.` where `{value!r}` is the repr of the original (un-normalized) input value, and `{names}` is the normalized forms of the matching choices, sorted ascending (plain string sort) and joined with `", "`. Example: `Choice(["slow", "silent", "loud"], allow_prefix=True)` with input `"s"` gives `'s' is ambiguous; it matches: silent, slow.` Through a command invocation this yields exit code 2 and the usual `Error: Invalid value for '--opt': ...` usage output.
4. **No match.** If nothing matches (neither exactly nor by prefix), the normal invalid choice message from `get_invalid_choice_message` is used, unchanged (e.g. `'x' is not one of 'a', 'b'.`).

### Examples

- `Choice(["verbose","quiet"], allow_prefix=True)`: `"verbose"` -> `"verbose"`; `"v"` -> `"verbose"`; `"q"` -> `"quiet"`; `"x"` -> fails `'x' is not one of 'verbose', 'quiet'.`
- `case_sensitive=False`: `Choice(["Verbose","Quiet"], case_sensitive=False, allow_prefix=True)`: `"VER"` -> `"Verbose"`. With `case_sensitive=True`, `"VER"` fails as invalid choice, and `"Ver"` -> `"Verbose"`.
- Non-str choices: for an enum, the prefix is matched against member names (normalized) and the enum member itself is returned; for e.g. integer choices `[10, 20, 100]`, normalized forms are `"10"`, `"20"`, `"100"`; input `"2"` -> `20`; input `"1"` is ambiguous: `'1' is ambiguous; it matches: 10, 100.`; input `"10"` -> `10` (exact).
- The `token_normalize_func` of the context is applied to the input and to the choices before comparison, as it already is for exact matching.

## 3. Errors

- Exception type: `click.BadParameter` (subclass of `UsageError`, exit code 2 when raised inside a command).
- Ambiguity message exactly as in section 2 (the substring `is ambiguous; it matches` is stable).
- No other new messages.

## 4. Edge cases

- **Empty string** is never treated as a prefix: input `""` (after normalization) only matches a choice whose normalized form is `""` exactly; otherwise it fails with the normal invalid choice message (not the ambiguity message).
- **Repeated use / multiple=True**: each value is resolved independently; the result is a tuple of full choices.
- **Defaults**: a default value goes through `convert` as usual, so a default that is a unique prefix is resolved to the full choice.
- **Duplicates**: choices whose normalized forms collide are not supported (unchanged); behaviour then is unspecified for prefix matching.
- **Input already a choice object** (e.g. enum member passed from Python): normalizes to its name and matches exactly.
- **Help and metavar**: `get_metavar`, `get_missing_message`, and `__repr__` are unchanged (`repr` does not mention `allow_prefix`).
- **Prompts**: `prompt(type=Choice(..., allow_prefix=True))` uses the same conversion, so prefixes are accepted.

## 5. Non-goals

- No change to `shell_complete`; it behaves exactly as before regardless of `allow_prefix`.
- No minimum prefix length, no fuzzy/substring/infix matching.
- No new command-line flag, no change to the `Option`/`Argument` signatures.
- No change to how `get_invalid_choice_message` or `normalize_choice` behave or are called.
- No change to `Group` command-name abbreviation.

## 6. Backwards compatibility

- Default `allow_prefix=False` leaves all conversion, error messages, help output, metavars, completion and `repr` identical.
- `Choice.to_info_dict()` gains the key `"allow_prefix"` (value `False` by default) for every `Choice`. Existing tests that compare the info dict of a `Choice` must be updated only if they assert exact equality; the repository's existing tests are kept as-is, so the key is added in `Choice.to_info_dict()` only; no other type's info dict, and no `Context.to_info_dict()` output for commands without a `Choice`, changes.
- Subclasses of `Choice` that define their own `__init__` with the old two-parameter call to `super().__init__` continue to work.

## 7. Docs and changelog

- `docs/parameter-types.md` Choice section documents `allow_prefix` with a short example and a `versionadded` note.
- `CHANGES.md` gets an entry under the topmost (current) version stating that `Choice` accepts `allow_prefix`.
