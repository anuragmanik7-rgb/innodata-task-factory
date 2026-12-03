# Contract: `click.ByteSize` parameter type

## 1. New public names

| Name | Where | Kind |
|---|---|---|
| `ByteSize` | `click.types.ByteSize`, re-exported as `click.ByteSize` | class |
| `ByteSize.name` | class attribute | `str`, value `"bytesize"` |
| `ByteSize.min`, `ByteSize.max` | instance attributes | `int | None` |
| `ByteSize.binary` | instance attribute | `bool` |

No `BYTESIZE` singleton is added. No decorator, flag or new option keyword is added. `ByteSizeInfoDict` is an internal `TypedDict` in `click/types.py` and is not exported from `click/__init__.py`.

### Signature

```python
class ByteSize(ParamType[int]):
    name = "bytesize"

    def __init__(self, min: int | None = None, max: int | None = None, binary: bool = False) -> None: ...
    def to_info_dict(self) -> ByteSizeInfoDict: ...
    def get_metavar(self, param: Parameter, ctx: Context) -> str: ...
    def convert(self, value: t.Any, param: Parameter | None, ctx: Context | None) -> int: ...
```

- The constructor arguments may be passed positionally or by keyword. They are stored unchanged as `self.min`, `self.max`, `self.binary`.
- The constructor does not validate its arguments. `min > max` and negative bounds are accepted without error.
- The import line in `click/__init__.py` is `from .types import ByteSize as ByteSize`, placed between the `BOOL` and `Choice` imports.

## 2. Behaviour of `convert`

### 2.1 Input that is already an int

If `isinstance(value, int)` and `not isinstance(value, bool)`:
- A value `>= 0` is treated as a byte count and returned unchanged.
- Min/max bounds (2.4) are still applied to it.
- A negative int fails with the invalid message (2.3), e.g. `'-5' is not a valid byte size.`

A `bool` is not accepted as an int. It is handled like any other non-str value (next paragraph).

Any other non-`str` value (float, bytes, bool, list, ...) fails with the invalid message, formatted from `str(value)`.

### 2.2 String grammar

A string value is parsed against this regular expression, compiled with `re.ASCII`, and matched on the whole string:

```
^\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]*)\s*$
```

- The number is one or more ASCII digits, optionally followed by `.` and one or more digits.
- These forms are invalid: `.5`, `5.`, `+5`, `-5`, `1e3`, `1_000`, `1,5`, and the empty string or whitespace-only string.
- The unit is optional and case-insensitive. It may be separated from the number by whitespace.
- Leading and trailing whitespace is ignored.

Unit table (lowercased unit -> multiplier):

| Unit | Multiplier |
|---|---|
| `` (none), `b` | 1 |
| `kb` | 1000 |
| `mb` | 1000**2 |
| `gb` | 1000**3 |
| `tb` | 1000**4 |
| `kib` | 1024 |
| `mib` | 1024**2 |
| `gib` | 1024**3 |
| `tib` | 1024**4 |
| `k`, `m`, `g`, `t` | 1000, 1000**2, 1000**3, 1000**4 when `binary=False`; 1024, 1024**2, 1024**3, 1024**4 when `binary=True` |

- `binary` affects only the bare single letters `k`/`m`/`g`/`t`.
- `KB`/`MB`/`GB`/`TB` stay powers of 1000 even when `binary=True`.
- `KiB`/`MiB`/`GiB`/`TiB` stay powers of 1024 even when `binary=False`.
- Any other unit string is invalid: `XB`, `Ki`, `iB`, `kbb`, `bytes`, `kb2`.

The result is `int(Decimal(number_text) * multiplier)`. It is computed with exact decimal arithmetic (`decimal.Decimal`, or `fractions.Fraction`), not binary floats, and truncated toward zero.

Examples:

| Input | Result |
|---|---|
| `"10"` | `10` |
| `"10KB"` | `10000` |
| `"10KiB"` | `10240` |
| `"1.5MB"` | `1500000` |
| `"2gib"` | `2147483648` |
| `"5 MB"` | `5000000` |
| `"  7 b "` | `7` |
| `"0.0009KB"` | `0` |
| `"1.1KB"` | `1100` |
| `"1.5"` | `1` |
| `"2g"`, binary=False | `2000000000` |
| `"2g"`, binary=True | `2147483648` |
| `"K"` | invalid (no number) |
| `"1k"`, binary=False | `1000` |
| `"1k"`, binary=True | `1024` |
| `"1K"`, binary=True | `1024` |

### 2.3 Invalid input

Message, exactly: `'{value}' is not a valid byte size.` where `{value}` is `str(value)` wrapped in literal single quotes. It is not `repr`, so a string containing a quote is not re-escaped.

- `'abc' is not a valid byte size.`
- `'5XB' is not a valid byte size.`
- `'-5KB' is not a valid byte size.`
- `'' is not a valid byte size.`

Failure is raised through `self.fail(message, param, ctx)`, i.e. `click.BadParameter`. When run through a command:
- Exit code is 2.
- stderr contains the usage line, then `Error: Invalid value for '--size': 'abc' is not a valid byte size.` for an option named `--size`.
- For an argument it is `Invalid value for 'SIZE':` instead of the option name, with the argument's own metavar.

### 2.4 Bounds

Bounds are checked after conversion, in the order below, and are inclusive. A value equal to `min` or `max` passes.

1. If `min is not None and result < min`, fail with `{result} bytes is less than the minimum of {min} bytes.`
   - Example: `min=1000`, input `"999"` -> `999 bytes is less than the minimum of 1000 bytes.`
2. If `max is not None and result > max`, fail with `{result} bytes is greater than the maximum of {max} bytes.`
   - Example: `max=2000`, input `"3KB"` -> `3000 bytes is greater than the maximum of 2000 bytes.`

There is no pluralisation: `1 bytes` is correct. Failure is `BadParameter`, exit code 2, and the CLI text is `Error: Invalid value for '--size': 999 bytes is less than the minimum of 1000 bytes.` The numbers are plain decimal integers (`str(int)`), with no thousands separators.

### 2.5 `None`

`ByteSize()(None)` returns `None`. This is the inherited `ParamType.__call__` behaviour and `convert` is not called.

### 2.6 `get_metavar` and `to_info_dict`

- `get_metavar(param, ctx)` returns `"SIZE"`.
  - Help shows e.g. `--size SIZE`.
  - An argument's usage line shows `SIZE`, unless the argument's metavar is overridden by `metavar=`.
  - Bounds are not shown in help.
- `to_info_dict()` returns exactly:
  `{"param_type": "ByteSize", "name": "bytesize", "min": <min>, "max": <max>, "binary": <binary>}`
  - Key order is irrelevant to the tests.
  - Because `convert_type` and the default `to_info_dict` derive `param_type` from the class name, `param_type` is `"ByteSize"`.

## 3. Interaction with existing features

- **Option/argument use.** `@click.option("--size", type=click.ByteSize())` gives `int`.
- **`default`.** A string default (`default="10KB"`) is converted: the callback receives `10000`. An int default is passed through (2.1). `show_default` displays the raw default as given. The type is never inferred from a default; it must be passed explicitly.
- **`required`.** The inherited missing-parameter behaviour is unchanged. `get_missing_message` is not overridden.
- **`multiple=True` and `nargs`.** Each item is converted independently. With `multiple=True` the result is a tuple of ints. In `Tuple` types it works as an ordinary element type.
- **Envvars.** The envvar string is converted with the same rules. `envvar_list_splitter` is the default (`None`, split on whitespace), so `multiple=True` envvar `"1KB 2MB"` gives `(1000, 2000000)`.
- **Prompts.** `convert` must work with `param=None, ctx=None`.
- **Shell completion.** Not overridden. It inherits `[]` (no completions).
- **Repeated use.** An instance is stateless apart from its constructor attributes, so it can be reused across parameters and calls.

## 4. Non-goals

- No `BYTESIZE` singleton and no automatic type inference from a Python type or default.
- No formatting of bytes back to a human-readable string (no `format_size` helper).
- No exponent notation, signs, thousands separators, or locale-aware decimals.
- No petabyte or larger units, no bit units (`Kb`, `bit`), no unit plural words (`bytes`, `kilobytes`).
- No clamping, no open-bound options, and no min/max validation in `__init__`.
- No custom shell completion, no `envvar_list_splitter` override.
- No change to `ParamType`, `IntRange`, or any other existing class.
- Output is always `int`, never `float` or `Decimal`.

## 5. Backwards compatibility

- All existing public names, signatures and messages are unchanged. Importing `click` raises no warnings.
- `click.types` gains only `ByteSize` and the internal `ByteSizeInfoDict`.
- Existing `to_info_dict` output of other types is unchanged.
- Existing tests continue to pass.

## 6. Documentation and changelog

- `docs/parameter-types.md`: add a `### ByteSize` section under Built-in Types Examples with a short example, and an `autoclass:: ByteSize` (`:noindex:`) entry in the Built-in Types Listing, in alphabetical position before `Choice`.
- `CHANGES.md`: add one bullet to the topmost version section, e.g. "Add {class}`ByteSize` parameter type that parses human-readable sizes such as `10KB`, `1.5MiB` or `2g` into an integer number of bytes."
- The `ByteSize` docstring includes `.. versionadded:: 8.5.1`.