# Contract: `click.ByteSize` parameter type

## 1. New public names

### `click.types.ByteSize`, re-exported as `click.ByteSize`

```python
class ByteSize(ParamType[int]):
    name: str = "bytesize"          # class attribute
    min: int | None
    max: int | None
    binary: bool

    def __init__(self, min: int | None = None, max: int | None = None, binary: bool = False) -> None: ...
    def to_info_dict(self) -> dict  # ParamTypeInfoDict plus min, max, binary
    def get_metavar(self, param: Parameter, ctx: Context) -> str   # returns "SIZE"
    def convert(self, value: Any, param: Parameter | None, ctx: Context | None) -> int
```

- The parameters are `min`, `max` and `binary`, in that order. They may be passed positionally or by keyword.
- The constructor stores them unchanged as the attributes `min`, `max` and `binary`.
- The constructor does no validation. It does not check `min <= max` and does not check types.
- `min` and `max` are integer byte counts. They are not size strings.
- `click.ByteSize` must be importable and listed in `src/click/__init__.py` as `from .types import ByteSize as ByteSize`.
- No `BYTESIZE` singleton is added.
- `ByteSize` is never inferred by `convert_type` from a default or a Python type.
- Using it from a command looks like `@click.option("--size", type=click.ByteSize())`.

## 2. Normal behaviour of `convert`

### Accepted string grammar

The whole string must match all of the following, otherwise it is invalid (section 3).

1. Optional leading whitespace.
2. A number: one or more ASCII digits `0-9`, optionally followed by `.` and one or more ASCII digits.
   - Leading zeros are allowed, so `"010"` is 10.
   - There is no sign, exponent, underscore, thousands separator or non-ASCII digit.
   - `".5"`, `"5."`, `"1e3"`, `"+5"` and `"1_000"` are invalid.
3. Optional whitespace between the number and the unit. This is any run of whitespace characters (space, tab, newline, CR, VT, FF), including a run of several.
4. Optional unit, matched case-insensitively. Allowed units: `B`, `K`, `KB`, `M`, `MB`, `G`, `GB`, `T`, `TB`, `KiB`, `MiB`, `GiB`, `TiB`.
5. Optional trailing whitespace.

Whitespace inside the number is not allowed. `"1 .5"` is invalid.

An empty string or a whitespace-only string is invalid.

### Multipliers

| unit (any case) | multiplier |
|---|---|
| none, `B` | 1 |
| `KB`, `MB`, `GB`, `TB` | 1000, 1000^2, 1000^3, 1000^4 (always, regardless of `binary`) |
| `KiB`, `MiB`, `GiB`, `TiB` | 1024, 1024^2, 1024^3, 1024^4 (always, regardless of `binary`) |
| bare `K`, `M`, `G`, `T` | powers of 1024 if `binary=True`, otherwise powers of 1000 |

### Result

- The result is an `int` equal to number x multiplier, truncated toward zero.
- It is computed exactly, with no floating-point error. For example `"1.15KB"` gives `1150`, `"0.1KB"` gives `100`, and `"9007199254740993"` gives `9007199254740993`.
- There is no upper limit on the size of the result.
- Fractional bytes are truncated: `"1.5B"` gives `1`, `"0.9"` gives `0`, and `"2.9999999"` gives `2`.

### Examples (default `ByteSize()` unless noted)

| input | result |
|---|---|
| `"10"` | `10` |
| `"0"` | `0` |
| `"10KB"` | `10000` |
| `"10KiB"` | `10240` |
| `"1.5MB"` | `1500000` |
| `"2gib"` | `2147483648` |
| `"5 MB"` | `5000000` |
| `"  5\tMB  "` | `5000000` |
| `"2g"` | `2000000000` |
| `"2g"` with `binary=True` | `2147483648` |
| `"K"`-style bare letter: `"1k"` | `1000` (with `binary=True`: `1024`) |
| `"1kb"` with `binary=True` | `1000` |
| `"1Kb"`, `"1kB"`, `"1KB"` | all `1000` |
| `"5b"` | `5` |
| `"1TiB"` | `1099511627776` |

### Non-string input

- An `int` passed directly is returned unchanged, as the same value. It is never reinterpreted.
- Bounds (below) still apply to it.
- No "invalid" check applies to it, so a negative `int` is returned unchanged unless a bound rejects it.
- Any other non-`str`, non-`int` value (for example `float`, `bytes`, `list`) fails as invalid, using `str(value)` in the message.
- `None` is handled by `ParamType.__call__` and returns `None`, as for every type.

### Bounds

- Bounds are inclusive and are checked on the final integer result, after truncation.
- A `None` bound means unbounded in that direction.
- The minimum is checked first, then the maximum.

### `convert` with no param or ctx

`convert(value, None, None)` must work, with the same results and failures. This covers the prompt case.

### Metavar and `to_info_dict`

- `get_metavar(param, ctx)` always returns the string `"SIZE"`. It does not return `None` and does not depend on bounds or `binary`.
- Consequently `--help` shows `--size SIZE` for an option using this type.
- `ByteSize(min=1, max=2, binary=True).to_info_dict()` returns exactly `{"param_type": "ByteSize", "name": "bytesize", "min": 1, "max": 2, "binary": True}`.
- With defaults, `min` and `max` are `None` and `binary` is `False`.

## 3. Error messages, exception type and exit code

All failures call `ParamType.fail`, which raises `click.BadParameter`.

- **Invalid text:** `'{value}' is not a valid byte size.`
  - `{value}` is the original input, `str(value)`, unstripped and unmodified.
  - It is wrapped in literal single quotes. It is not `repr`, so no escaping happens.
  - `"abc"` gives `'abc' is not a valid byte size.`
  - `"5XB"` gives `'5XB' is not a valid byte size.`
  - `"-5KB"` gives `'-5KB' is not a valid byte size.`
  - `"  abc "` gives `'  abc ' is not a valid byte size.`
- **Below the minimum:** `{bytes} bytes is less than the minimum of {min} bytes.`
  - With `min=1000`, `"999"` gives `999 bytes is less than the minimum of 1000 bytes.`
  - The word `bytes` is always plural, even for 1.
- **Above the maximum:** `{bytes} bytes is greater than the maximum of {max} bytes.`
  - With `max=2000`, `"3KB"` gives `3000 bytes is greater than the maximum of 2000 bytes.`
- `{bytes}`, `{min}` and `{max}` are decimal integers.

Through a command run via `CliRunner`, the output contains `Error: Invalid value for '--size': <message>` after the usage lines, and the exit code is 2. For example: `Error: Invalid value for '--size': 'abc' is not a valid byte size.`

The message strings should be wrapped with the same gettext helper that other messages in `types.py` use. This is invisible in English.

## 4. Edge cases and interactions

- **Case:** units are case-insensitive. Bare `b` means bytes.
- **Units that are invalid:** `"KB"` alone (no number), `"5 K B"`, `"5KBB"`, `"5Ki"`, `"5ib"`, `"5PB"`, `"5XB"`, `"abc"`, `""` and `"   "`.
- **Negative:** `"-5"` and `"-5KB"` are invalid text and get the invalid message. Bounds are not consulted.
- **Bound after truncation:** with `min=1`, `"0.5"` gives `0 bytes is less than the minimum of 1 bytes.`
- **Default values:** `default="10KB"` is converted like command-line text, so the command receives `10000`. `default=4096` (an int) is passed through, and bounds apply to it.
- **Environment variables:** an `envvar` string is converted like command-line text. With `multiple=True` or `nargs>1`, the value is split by the default whitespace splitter. So `"5 MB"` in an envvar for such a parameter becomes two items, `"5"` and `"MB"`, and `"MB"` is invalid. `envvar_list_splitter` is not overridden.
- **`multiple=True` and `nargs`:** each item is converted independently. The first failing item raises the error.
- **`required=True`:** unchanged. A missing value gives the normal missing-parameter message. The type's `get_missing_message` is not overridden and returns `None`.
- **Shell completion:** no completions. `shell_complete` inherits the base behaviour and returns `[]`.
- **Bounds with `binary`:** `binary` only changes bare `K`/`M`/`G`/`T`. Bounds are plain byte integers.
- No warnings of any kind may be emitted by creating or using the type. The test environment turns warnings into errors.

## 5. Non-goals

- No `BYTESIZE` singleton and no auto-inference from `default` or from a Python type.
- No formatting of byte counts back to human-readable text (no inverse function).
- No support for `P`/`E`/`PB`/`PiB` units, bits (`Mb` means megabytes), signs, exponents, thousands separators or locale decimal commas.
- No `clamp`, `min_open` or `max_open` options.
- No parsing of size strings in `min` or `max`.
- No custom `__repr__` or `__eq__` is required. Tests do not assert on `repr`.
- No change to how help text shows defaults.
- No shell completion.
- No new module-level import of any standard-library module in `types.py` (existing import-time checks must keep passing).

## 6. Backwards compatibility

- Every existing public name, `to_info_dict()` output, help text, repr and error message is unchanged for code that does not use `ByteSize`.
- `ParamType.to_info_dict` and `convert_type` behave as before.
- Existing tests must continue to pass unmodified.
- The only additions are `ByteSize`, its export from `click`, its docs entry and a changelog entry.

## 7. Documentation and changelog

- `docs/parameter-types.md`:
  - Add a short "ByteSize" example section.
  - Add an `autoclass:: ByteSize` entry to the built-in types listing, alphabetically between `Choice` and `DateTime`.
- The class docstring contains `.. versionadded:: 8.6.0`.
- `CHANGES.md`: add a new unreleased section above `## Version 8.5.1`, titled `## Version 8.6.0` with `Unreleased` beneath it. It contains one bullet that begins `Add {class}`ByteSize`` and describes the type.