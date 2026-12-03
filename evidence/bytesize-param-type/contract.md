# Contract: `click.ByteSize` parameter type

## 1. New public names

| Name | Location | Notes |
|---|---|---|
| `ByteSize` | defined in `src/click/types.py`, re-exported in `src/click/__init__.py` as `from .types import ByteSize as ByteSize` | the only new public name |
| `ByteSizeInfoDict` | `src/click/types.py` only (a `TypedDict` subclassing `ParamTypeInfoDict`), NOT exported from `click` | typing helper for `to_info_dict`. It is not a public name for tests. |

```python
class ByteSize(ParamType[int]):
    name = "bytesize"
    min: int | None
    max: int | None
    binary: bool

    def __init__(self, min: int | None = None, max: int | None = None, binary: bool = False) -> None: ...
    def to_info_dict(self) -> ByteSizeInfoDict: ...
    def get_metavar(self, param: Parameter, ctx: Context) -> str: ...
    def convert(self, value: t.Any, param: Parameter | None, ctx: Context | None) -> int: ...
    def __repr__(self) -> str: ...
```

- `min`, `max` and `binary` are stored unchanged as public instance attributes of the same names. `ByteSize(1, 2, True)` (positional) and the keyword form are both valid.
- No `BYTESIZE` singleton is added. `convert_type` is not changed, so no Python type or default value infers `ByteSize`. It must be passed explicitly, e.g. `type=click.ByteSize()`.
- `__init__` performs no validation. `min > max`, negative bounds and similar are accepted silently. They simply make some or all values fail the bound checks below.

## 2. Parsing rules (string input)

For a `str` value the grammar is, applied with `re.ASCII`:

```
^\s*(\d+(?:\.\d+)?)\s*([A-Za-z]*)\s*$
```

- Group 1 is the number. Digits only, with an optional fractional part. Both an integer part and, if a `.` is present, a fractional part are required. So `5`, `5.0` and `0.5` are valid, while `.5`, `5.`, `+5`, `-5`, `1e3`, `1,000`, `1_000`, non-ASCII digits and a non-breaking space are invalid.
- Group 2 is the unit, possibly empty, and is matched case-insensitively (lower-case it before lookup). Leading and trailing ASCII whitespace is ignored. Zero or more ASCII whitespace characters may separate number and unit.
- Unit table (key = lower-cased unit, value = multiplier):
  - `""`, `b` -> 1
  - `kb` -> 1000, `mb` -> 1000**2, `gb` -> 1000**3, `tb` -> 1000**4. These are always decimal, even when `binary=True`.
  - `kib` -> 1024, `mib` -> 1024**2, `gib` -> 1024**3, `tib` -> 1024**4. These are always binary.
  - `k`, `m`, `g`, `t` (bare single letters) -> powers of 1000 when `binary=False`, powers of 1024 when `binary=True`.
  - Any other unit (e.g. `XB`, `Ki`, `bytes`, `KIBB`, `PB`) is invalid.
- The result is computed exactly (no binary floating point): `int(fractions.Fraction(number_text) * multiplier)`. This truncates toward zero. So `1.5MB` -> `1500000`, `0.5` -> `0`, `1.9` -> `1`, `0.1KB` -> `100`, `1.0000001KB` -> `1000`.
- Examples (`binary=False` unless stated):
  - `'10'` -> `10`
  - `'10KB'` -> `10000`
  - `'10KiB'` -> `10240`
  - `'1.5MB'` -> `1500000`
  - `'2gib'` -> `2147483648`
  - `'5 MB'` -> `5000000`
  - `'  7  k  '` -> `7000`
  - `'2g'` -> `2000000000`
  - `'K'`: invalid, because a number is required. `'1K'` -> `1000`; with `binary=True` it is `1024`.
  - `'1KB'` with `binary=True` -> `1000`
  - `'1B'` -> `1`
  - `'0'` -> `0`

## 3. Non-string input

- A value that is an `int` and not a `bool` is returned unchanged as the converted value (no unit parsing), but it is still subject to the min/max checks below. A negative `int` is therefore accepted unless `min` rejects it.
- Any other non-`str` value (`float`, `bool`, `bytes`, `list`, ...) fails with the invalid message, using `str(value)` for `{value}`.
- `None` is never passed to `convert` (the base `__call__` handles it).
- `ByteSize()` may be called directly: `ByteSize()("10KB")` -> `10000`. With `ctx=None, param=None` it works the same, so it works with prompts.

## 4. Errors

All failures are raised via `self.fail(...)`, i.e. `click.BadParameter` (a `UsageError`, exit code 2). Messages are passed through `gettext` (`_`) with `str.format`.

1. Invalid text, or negative number, or bad unit, or empty/whitespace-only string, or an unsupported non-str type:
   `'{value}' is not a valid byte size.`
   where `{value}` is the original input, un-stripped, wrapped in literal single quotes (not `repr`). Example: `'abc' is not a valid byte size.`, `'-5KB' is not a valid byte size.`, `'5XB' is not a valid byte size.`, `'' is not a valid byte size.`.
2. After a successful parse (or after receiving an `int`), with `n` the resulting integer count, the minimum is checked first, then the maximum. Bounds are inclusive, so `n == min` and `n == max` are accepted.
   - If `min is not None and n < min`: `{n} bytes is less than the minimum of {min} bytes.` Example with `min=1000`, input `'999'`: `999 bytes is less than the minimum of 1000 bytes.`
   - Else if `max is not None and n > max`: `{n} bytes is greater than the maximum of {max} bytes.` Example with `max=2000`, input `'3KB'`: `3000 bytes is greater than the maximum of 2000 bytes.`
   - No pluralization logic. `1 bytes` is the literal output.
   - The bound check uses the truncated integer.

Through a command, the output is the standard click form, with exit code 2:
```
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--size': 'abc' is not a valid byte size.
```
For an argument the part is `Invalid value for 'SIZE':` (argument name in upper case, per click's existing behaviour).

## 5. Metadata

- `get_metavar(param, ctx)` returns exactly `"SIZE"` for options and arguments, regardless of `required`. Help therefore shows e.g. `--size SIZE`.
- `to_info_dict()` returns exactly `{"param_type": "ByteSize", "name": "bytesize", "min": <min>, "max": <max>, "binary": <binary>}` (dict equality, key order irrelevant). The `min`/`max` values are the stored ones, `None` if unset.
- `repr(ByteSize(min=1, max=None, binary=True))` is `ByteSize(min=1, max=None, binary=True)`, i.e. `f"ByteSize(min={self.min!r}, max={self.max!r}, binary={self.binary!r})"`.

## 6. Interaction with existing features

- `default`: a default is converted by the same path. `default="1MiB"` gives `1048576`. `default=4096` (int) is returned as-is after bound checking. A string default that violates the bounds fails when processed, like any invalid value.
- `required=True`, a missing value, `multiple=True` and `nargs`: no special handling. `multiple=True` gives a tuple of ints, e.g. `--size 1KB --size 2KB` -> `(1000, 2000)`. `nargs=2` converts each element independently.
- Environment variables: the value is taken as a string and converted normally. `envvar_list_splitter` is the base default (`None`, split on whitespace), so with `multiple=True` an env value `"1KB 2MB"` gives `(1000, 2000000)`. Note that a single value containing a space, such as `"5 MB"` from an env var, is parsed whole when `multiple=False`.
- Shell completion: no completions are produced (inherits `ParamType.shell_complete`, returning `[]`).
- `show_default`: help shows the raw default value as for any other type. Nothing is formatted back into units.
- `Context.to_info_dict()` nests the dict from section 5 under the parameter's `type`.
- The class is not a `CompositeParamType`, so `arity` is `1` and `is_composite` is `False`.

## 7. Non-goals

- No `BYTESIZE` singleton, no type inference in `convert_type`, no new decorator or flag.
- No formatting of byte counts back to human-readable text. No pluralization.
- No units beyond `B/K/KB/M/MB/G/GB/T/TB/KiB/MiB/GiB/TiB` and the single letters. No `PB`, `EB`, `Ki`, `bits`, `bytes`.
- No scientific notation, signs, thousands separators, locale handling or a `clamp` option.
- No validation of `min`/`max`/`binary` arguments at construction time.
- No custom shell completion.

## 8. Backwards compatibility

- No existing function, class, message, help text, repr or `to_info_dict()` output changes for code that does not use `ByteSize`. All existing tests must keep passing unchanged.
- The only change to `click/__init__.py` is the added re-export of `ByteSize`.
- `ByteSizeInfoDict` is not added to `click.__init__`.
- Importing `click` emits no warnings.

## 9. Docs and changelog

- `docs/parameter-types.md`: add a `### Byte Sizes` subsection under "Built-in Types Examples" (with a short example, `binary` and the min/max bounds explained), and add an `autoclass:: ByteSize` entry (with `:noindex:`) in the "Built-in Types Listing" in alphabetical position (before `Choice`). The class docstring carries `.. versionadded:: 8.6.0`.
- `CHANGES.md`: add a new top section `## Version 8.6.0` with the line `Unreleased`, and a bullet: "Add {class}`ByteSize` parameter type that parses human-readable sizes such as `10KB`, `1.5MiB` or `2g` into an integer number of bytes, with optional `min`, `max` and `binary` arguments."