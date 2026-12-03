Add a `click.ByteSize` parameter type for human-readable sizes

Command line tools often take sizes such as a cache limit, an upload cap or a buffer size. Today every project either writes its own callback to parse values like `10KB`, `1.5MiB` or `2g`, or makes users type raw byte counts. Click has no built-in type for this. Please add a `ByteSize` parameter type that converts such text into an integer number of bytes, with optional lower and upper bounds and a switch for whether bare single-letter units are decimal or binary.

## Requirements

### Public API

- Add the class `click.ByteSize`, a `ParamType` whose converted value is an `int`. It must be importable as `click.ByteSize`. Defined in `click.types` and re-exported from `click`.
- Signature: `ByteSize(min: int | None = None, max: int | None = None, binary: bool = False)`. Positional use (`ByteSize(1, 2, True)`) and keyword use are both valid.
- The class attribute `name` is `"bytesize"`.
- `min`, `max` and `binary` are stored unchanged as public instance attributes with the same names.
- The constructor does no validation. For example `min > max` or negative bounds are accepted silently and simply make some or all values fail the bound checks.
- Do not add a `BYTESIZE` singleton. Do not change `convert_type`: no Python type or default value infers `ByteSize`. It must be passed explicitly, e.g. `type=click.ByteSize()`.
- Do not export any new name from `click` other than `ByteSize`. A typed dict for `to_info_dict` may be defined in `click.types` (named `ByteSizeInfoDict`, subclassing `ParamTypeInfoDict`), but must not be exported from `click`.
- The type is not a composite type: `arity` is `1` and `is_composite` is `False`.
- It can be called directly, e.g. `click.ByteSize()("10KB")` returns `10000`. It also works with `ctx=None` and `param=None` (this is what prompts use), including calling `convert(value, None, None)` directly.

### Parsing strings

For a `str` value, match it with the ASCII-only regular expression `^\s*(\d+(?:\.\d+)?)\s*([A-Za-z]*)\s*$` (use `re.ASCII`).

- The number is ASCII digits with an optional fractional part. If a `.` is present, digits are required on both sides. Valid: `5`, `5.0`, `0.5`. Invalid: `.5`, `5.`, `+5`, `-5`, `1e3`, `1,000`, `1_000`, non-ASCII digits (e.g. U+0665 ARABIC-INDIC DIGIT FIVE) and a U+00A0 NO-BREAK SPACE between number and unit.
- Leading and trailing whitespace is ignored. Zero or more whitespace characters may separate the number from the unit.
- The unit is matched case-insensitively (lower-case it before lookup). It may be empty. Multipliers:
  - empty and `b`: 1
  - `kb`, `mb`, `gb`, `tb`: 1000, 1000**2, 1000**3, 1000**4. Always decimal, even when `binary=True`.
  - `kib`, `mib`, `gib`, `tib`: 1024, 1024**2, 1024**3, 1024**4. Always binary.
  - `k`, `m`, `g`, `t` (bare single letters): powers of 1000 when `binary=False`, powers of 1024 when `binary=True`.
  - Any other unit is invalid, for example `XB`, `Ki`, `bytes`, `KIBB`, `PB`.
- A number is required, so `K` alone is invalid.
- The result is computed exactly without binary floating point: `int(fractions.Fraction(number_text) * multiplier)`, which truncates toward zero. So `1.5MB` gives `1500000`, `0.5` gives `0`, `1.9` gives `1`, `0.1KB` gives `100`, `1.0000001KB` gives `1000`.
- More examples with `binary=False`: `"10"` -> 10, `"10KB"` -> 10000, `"10KiB"` -> 10240, `"2gib"` -> 2147483648, `"5 MB"` -> 5000000, `"  7  k  "` -> 7000, `"2g"` -> 2000000000, `"1K"` -> 1000, `"1B"` -> 1, `"0"` -> 0, `"1tb"` -> 1000**4, `"1TiB"` -> 1024**4. With `binary=True`: `"1K"` -> 1024, `"1m"` -> 1024**2, `"1g"` -> 1024**3, `"1t"` -> 1024**4, `"1KB"` -> 1000, `"1MB"` -> 1000**2, `"1KiB"` -> 1024, `"2"` -> 2.

### Non-string input

- An `int` that is not a `bool` is returned unchanged (no unit parsing) but is still subject to the min/max checks. A negative int is accepted unless `min` rejects it.
- Any other non-`str` value (`float`, `bool`, `bytes`, `list`, ...) fails with the invalid-value message below, using `str(value)` as the value text. For example `True` gives `'True' is not a valid byte size.`, `1.5` gives `'1.5' is not a valid byte size.`, `[1]` gives `'[1]' is not a valid byte size.`, and `b"10"` gives `"'" + str(b"10") + "' is not a valid byte size."`, i.e. `'b'10'' is not a valid byte size.` (the text from `str()` is inserted as-is, with no extra escaping).

### Errors

All failures go through `self.fail(...)`, so they raise `click.BadParameter` (exit code 2 on the command line). The `message` attribute of the raised exception is exactly the text below. Messages are translatable via `gettext` and formatted with `str.format`.

1. Invalid value (no regex match, negative or signed number, unknown unit, empty or whitespace-only string, unsupported non-str type):
   `'{value}' is not a valid byte size.`
   `{value}` is the original input exactly as given (not stripped, not escaped), wrapped in literal single quotes (not `repr`). This also applies to a whitespace-only string such as `"   "` and to `"\u0665"`: the raw input is used. Examples: `'abc' is not a valid byte size.`, `'-5KB' is not a valid byte size.`, `'' is not a valid byte size.`, and for input `"  zz "` the message is `'  zz ' is not a valid byte size.`.
2. After a successful parse (or after receiving an int), let `n` be the resulting integer. Check the minimum first, then the maximum. Bounds are inclusive.
   - If `min is not None and n < min`: `{n} bytes is less than the minimum of {min} bytes.`
   - Otherwise, if `max is not None and n > max`: `{n} bytes is greater than the maximum of {max} bytes.`
   - No pluralization: `1 bytes` is the literal text.
   - The check uses the truncated integer, so `ByteSize(min=1)("0.9")` fails.
   - Example: with `min=1000`, `"999"` gives `999 bytes is less than the minimum of 1000 bytes.`; with `max=2000`, `"3KB"` gives `3000 bytes is greater than the maximum of 2000 bytes.`. With `min=10, max=5`, the value `"7"` fails with the minimum message. Passing the int `6` with `max=5` gives `6 bytes is greater than the maximum of 5 bytes.`

Through a command the error has the standard click form:

```
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--size': 'abc' is not a valid byte size.
```

For an argument it reads `Invalid value for 'SIZE': ...`, for example `Invalid value for 'SIZE': 1000 bytes is greater than the maximum of 10 bytes.` The usage line for a command with a single `SIZE` argument and no other options is rendered by click's standard rules as `Usage: cli [OPTIONS] SIZE` (the `[OPTIONS]` part appears because of the automatic `--help` option); no special handling is needed for this.

### Metadata

- `get_metavar(param, ctx)` returns exactly `"SIZE"` for options and arguments, whether or not required. Help shows e.g. `--size SIZE`.
- `to_info_dict()` returns a dict equal to `{"param_type": "ByteSize", "name": "bytesize", "min": <min>, "max": <max>, "binary": <binary>}`, with `None` for unset bounds. `Context.to_info_dict()` nests this under the parameter's `type`.
- `repr(ByteSize(min=1, max=None, binary=True))` is `ByteSize(min=1, max=None, binary=True)`, i.e. `ByteSize(min=<min!r>, max=<max!r>, binary=<binary!r>)`.

### Interaction with existing features

- Defaults go through the same conversion: `default="1MiB"` gives `1048576`; `default=4096` gives `4096` (after bound checks). A string default violating the bounds fails when processed, like any invalid value.
- `multiple=True` gives a tuple of ints (`--size 1KB --size 2KB` gives `(1000, 2000)`). `nargs=2` converts each element independently (`1K 2KiB` gives `(1000, 2048)` with defaults).
- Environment variables are read as strings and converted normally. The default env list splitter is kept (whitespace split), so with `multiple=True` the value `"1KB 2MB"` gives `(1000, 2000000)`. With `multiple=False` a value like `"5 MB"` is parsed as a whole and gives `5000000`. A command with both such options, given `SZ="5 MB"` and `MANY="1KB 2MB"`, and echoing `f"{size} {many}"`, prints `5000000 (1000, 2000000)`.
- Prompts work and use the type (input `3KB` yields `3000`, which the command can echo).
- No shell completions are produced (the default empty result).
- `show_default` displays the raw default as for any other type; nothing is formatted back into units.

## Documentation

- The class docstring should include `.. versionadded:: 8.6.0` and describe the arguments.
- In `docs/parameter-types.md`, add a `### Byte Sizes` subsection under "Built-in Types Examples" with a short example explaining `binary` and the min/max bounds. Add an `autoclass:: ByteSize` entry with `:noindex:` in the "Built-in Types Listing", placed alphabetically before `Choice`.
- In `CHANGES.md`, add a new top section `## Version 8.6.0` containing the line `Unreleased` and this bullet: "Add {class}`ByteSize` parameter type that parses human-readable sizes such as `10KB`, `1.5MiB` or `2g` into an integer number of bytes, with optional `min`, `max` and `binary` arguments."

## Usage

```python
@click.command()
@click.option("--size", type=click.ByteSize(min=1, max=10 * 1024**2, binary=True), default="1M")
def cli(size):
    click.echo(size)
```

```python
>>> click.ByteSize()("1.5MB")
1500000
>>> click.ByteSize(binary=True)("1K")
1024
```

## Constraints

- Do not modify or delete existing tests. All existing tests must pass unchanged.
- No existing function, class, message, help text, repr or `to_info_dict()` output may change for code not using `ByteSize` (e.g. `repr(click.INT)` stays `INT`, and `click.INT.to_info_dict()` stays `{"param_type": "Int", "name": "integer"}`).
- The only change to `click/__init__.py` is the added `ByteSize` re-export.
- Importing click must not emit any warnings.
- Keep the change focused. Follow the project style: type annotations, `from __future__ import annotations`, docstrings.
- Out of scope: units beyond those listed (no `PB`, `EB`, `Ki`, `bits`, `bytes`), signs, scientific notation, thousands separators, locale handling, a `clamp` option, formatting byte counts back to text, custom shell completion, validating constructor arguments.
