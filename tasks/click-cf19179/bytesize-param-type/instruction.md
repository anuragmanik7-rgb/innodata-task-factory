Add a `ByteSize` parameter type for human-readable sizes

Click has `INT` and `IntRange`, but nothing that accepts sizes the way users usually write them on a command line: `10KB`, `1.5MiB`, `2g`. Authors of tools that take buffer sizes, upload limits or quotas currently write their own callbacks or `ParamType` subclasses. Please add a built-in `click.ByteSize` parameter type that parses such strings into an integer number of bytes and optionally enforces bounds.

## Requirements

### New public name

- Add `class ByteSize(ParamType[int])` in `click/types.py`, re-exported as `click.ByteSize`. In `click/__init__.py` the import line is `from .types import ByteSize as ByteSize`, placed between the `BOOL` and `Choice` imports.
- Class attribute `name = "bytesize"`.
- Constructor: `ByteSize(min: int | None = None, max: int | None = None, binary: bool = False)`. The arguments may be given positionally or by keyword and are stored unchanged as the instance attributes `self.min`, `self.max` and `self.binary`. The constructor does no validation: `min > max` and negative bounds are accepted without error.
- Do NOT add a `BYTESIZE` singleton (`click.BYTESIZE` must not exist). Do not add any decorator, flag or option keyword. The type is never inferred from a default or a Python type; it must be passed explicitly.
- Methods: `to_info_dict(self) -> ByteSizeInfoDict`, `get_metavar(self, param, ctx) -> str`, `convert(self, value, param, ctx) -> int`. `ByteSizeInfoDict` is an internal `TypedDict` in `click/types.py` and is not exported from `click/__init__.py`.

### Converting values

**Values that are already ints.** If `isinstance(value, int)` and it is not a `bool`:
- A value `>= 0` is treated as a byte count and returned unchanged (still subject to the bounds below).
- A negative int fails with the invalid message, e.g. `'-5' is not a valid byte size.`

Any other non-`str` value (float, bytes, bool, list, ...) fails with the invalid message, using `str(value)`. For example `1.5` gives `'1.5' is not a valid byte size.`, `True` gives `'True' is not a valid byte size.`, `b"10"` gives `'b'10'' is not a valid byte size.`, and `[1]` gives `'[1]' is not a valid byte size.`

**String grammar.** A string is matched in full against this regular expression, compiled with `re.ASCII`:

```
^\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]*)\s*$
```

- The number is one or more ASCII digits, optionally followed by `.` and one or more digits. Invalid forms include `.5`, `5.`, `+5`, `-5`, `1e3`, `1_000`, `1,5`, the empty string, and whitespace-only strings. Non-ASCII digits such as U+0665 ARABIC-INDIC DIGIT FIVE are invalid.
- The unit is optional and case-insensitive, and may be separated from the number by whitespace. Leading and trailing whitespace is ignored.

Units (after lowercasing) and their multipliers:

| Unit | Multiplier |
|---|---|
| none, `b` | 1 |
| `kb`, `mb`, `gb`, `tb` | 1000, 1000**2, 1000**3, 1000**4 |
| `kib`, `mib`, `gib`, `tib` | 1024, 1024**2, 1024**3, 1024**4 |
| `k`, `m`, `g`, `t` | powers of 1000 when `binary=False`, powers of 1024 when `binary=True` |

`binary` affects only the bare single letters. `KB`/`MB`/`GB`/`TB` always use powers of 1000 and `KiB`/`MiB`/`GiB`/`TiB` always use powers of 1024, whatever `binary` is. Any other unit is invalid, for example `XB`, `Ki`, `iB`, `kbb`, `bytes`, `kb2`. A unit with no number (`"K"`) is invalid.

The result is `int(Decimal(number_text) * multiplier)`, using exact decimal arithmetic (not binary floats), truncated toward zero. The return type is always a plain `int`.

| Input | Result |
|---|---|
| `"10"` | 10 |
| `"10KB"` | 10000 |
| `"10KiB"` | 10240 |
| `"1.5MB"` | 1500000 |
| `"2gib"` | 2147483648 |
| `"5 MB"` | 5000000 |
| `"  7 b "` | 7 |
| `"0.0009KB"` | 0 |
| `"1.1KB"` | 1100 |
| `"1.5"` | 1 |
| `"2g"` (binary=False) | 2000000000 |
| `"2g"` (binary=True) | 2147483648 |
| `"1k"` (binary=False) | 1000 |
| `"1K"` (binary=True) | 1024 |

### Invalid input message

The message is exactly `'{value}' is not a valid byte size.`, where `{value}` is `str(value)` (the original, unmodified input; no stripping or normalisation) wrapped in literal single quotes. It is not `repr`, so quotes inside the value are not escaped (`"it's"` gives `'it's' is not a valid byte size.`). This applies to every invalid input, including whitespace-only strings: the input `"   "` (three spaces) gives `'   ' is not a valid byte size.` with the spaces preserved. Examples: `'abc' is not a valid byte size.`, `'' is not a valid byte size.`, `'-5KB' is not a valid byte size.`.

Failure is raised via `self.fail(message, param, ctx)`, i.e. `click.BadParameter`; the exception's `message` attribute is exactly the text above.

### Bounds

After a successful conversion (string or int input), bounds are checked in this order and are inclusive (a value equal to `min` or `max` passes):

1. If `min is not None and result < min`: fail with `{result} bytes is less than the minimum of {min} bytes.`
2. If `max is not None and result > max`: fail with `{result} bytes is greater than the maximum of {max} bytes.`

Examples: `min=1000`, input `"999"` gives `999 bytes is less than the minimum of 1000 bytes.`; `max=2000`, input `"3KB"` gives `3000 bytes is greater than the maximum of 2000 bytes.`. There is no pluralisation (`1 bytes` is correct) and numbers are plain `str(int)` with no separators. The minimum is checked first, so with `min=10, max=1` the input `"5"` reports the minimum error.

### None

`ByteSize()(None)` returns `None` (existing `ParamType.__call__` behaviour; `convert` is not called).

### Metavar and info dict

- `get_metavar` returns `"SIZE"`. Help shows `--size SIZE`; for an argument named `size` the usage line is built by click's normal rules, so a command `cli` with one such argument and no other parameters shows `Usage: cli [OPTIONS] SIZE`, unless `metavar=` overrides it. Bounds are not shown in help.
- `to_info_dict()` returns exactly `{"param_type": "ByteSize", "name": "bytesize", "min": <min>, "max": <max>, "binary": <binary>}`.

### Behaviour inside commands

- Using `@click.option("--size", type=click.ByteSize())` gives an `int` to the callback.
- Errors exit with code 2. The output has the usage line, then e.g. `Error: Invalid value for '--size': 'abc' is not a valid byte size.` or `Error: Invalid value for '--size': 999 bytes is less than the minimum of 1000 bytes.`. For an argument named `size` it reads `Invalid value for 'SIZE': ...`.
- A string `default="10KB"` is converted (the callback receives `10000`); an int default is passed through. `show_default` shows the raw default as written (`[default: 10KB]`).
- `required=True` missing-parameter behaviour is unchanged (`Missing option '--size'`); do not override `get_missing_message`.
- `multiple=True` and `nargs` convert each item independently (`multiple=True` yields a tuple of ints). It works as an element in tuple types such as `(click.ByteSize(), str)`; combining a tuple type with `nargs=2` on an option, and a `nargs=2` argument using `ByteSize`, follow click's existing rules, so one command may use `multiple=True` options, a tuple-typed `nargs=2` option and a `nargs=2` argument together, each converting its items with `ByteSize` as described.
- Environment variables are converted with the same rules; with `multiple=True`, the value `"1KB 2MB"` gives `(1000, 2000000)` (default whitespace splitting; do not override `envvar_list_splitter`).
- `convert` must work with `param=None, ctx=None` (as prompts use it).
- Shell completion is not overridden. An instance holds no state besides its constructor attributes and can be reused across parameters and calls.

## Examples

```python
@click.command()
@click.option("--size", type=click.ByteSize(min=1, max=10**6))
def cli(size):
    click.echo(size)
# cli --size 2KiB  -> 2048
# cli --size abc   -> exit 2, "Invalid value for '--size': 'abc' is not a valid byte size."

click.ByteSize(binary=True).convert("1k", None, None)  # 1024
```

## Constraints

- Do not modify or delete existing tests. All existing public names, signatures, messages and `to_info_dict` outputs of other types stay unchanged; do not change `ParamType`, `IntRange` or any other class. Importing click must not emit warnings.
- Keep the change focused, with type annotations and a docstring in the project style. The `ByteSize` docstring includes `.. versionadded:: 8.5.1`.
- Docs: in `docs/parameter-types.md` add a `### ByteSize` section with a short example under the built-in types examples, and an `autoclass:: ByteSize` entry with `:noindex:` in the built-in types listing, placed alphabetically before `Choice`.
- `CHANGES.md`: add one bullet to the topmost version section, e.g. "Add {class}`ByteSize` parameter type that parses human-readable sizes such as `10KB`, `1.5MiB` or `2g` into an integer number of bytes."
- Out of scope: formatting bytes back to strings, exponents, signs, thousands separators, petabyte or bit units, plural unit words, clamping, validation in `__init__`, custom completion.
