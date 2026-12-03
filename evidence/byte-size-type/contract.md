# Contract: `click.ByteSize` parameter type

## 1. New public names

- `click.types.ByteSize`, re-exported as `click.ByteSize` (listed in `click/__init__.py` in the same `from .types import X as X` style as the other types).
- Signature: `ByteSize(binary: bool = False, min: int | None = None, max: int | None = None)`. Arguments are accepted as keywords (and positionally in the order shown). It is a subclass of `ParamType`, usable as `type=click.ByteSize(...)` for options and arguments.
- Class attribute `name = "bytesize"`.
- Instance attributes `binary`, `min`, `max` hold the constructor values exactly as given.
- Metavar: `get_metavar(param, ctx)` returns `"SIZE"`. Help therefore shows `--max-size SIZE`.
- `convert(value, param, ctx)` returns `int`.
- `repr(ByteSize())` is `ByteSize(binary=False, min=None, max=None)`, with the actual values substituted.
- `ByteSize` has no new module-level constants. Names beginning with an underscore are not public.

## 2. Normal behaviour

A string value is parsed as: optional leading/trailing whitespace, a number, optional whitespace, an optional unit, optional trailing whitespace. The number is an unsigned decimal, either digits (`512`) or digits with a fractional part (`1.5`, `0.5`). A number written with only a fractional part, such as `.5`, is NOT valid. Exponents, signs other than a leading `-` (see errors), underscores and thousands separators are not valid.

Units are case-insensitive. The multipliers are:

| Unit | binary=False | binary=True |
|---|---|---|
| (none) or B | 1 | 1 |
| KB | 1000 | 1024 |
| MB | 1000^2 | 1024^2 |
| GB | 1000^3 | 1024^3 |
| TB | 1000^4 | 1024^4 |
| KiB | 1024 | 1024 |
| MiB | 1024^2 | 1024^2 |
| GiB | 1024^3 | 1024^3 |
| TiB | 1024^4 | 1024^4 |

The result is computed exactly (no floating-point error, so `0.1KB` is exactly 100 and `1.1MB` is exactly 1100000) and truncated toward zero to an `int`.

Examples (binary=False unless noted):
- `"512"` -> 512
- `"512B"` -> 512
- `"1KB"` -> 1000; with `binary=True` -> 1024
- `"1KiB"` -> 1024 either way
- `"1.5MB"` -> 1500000
- `"2gb"` == `"2GB"` -> 2000000000
- `"3 MB"` -> 3000000
- `"  3 mb  "` -> 3000000
- `"0.5B"` -> 0
- `"0"` -> 0

An `int` input value (including `bool`, which is an int) is returned unchanged, as an int, before any parsing. It is still checked against `min` and `max`. A non-str, non-int input (for example `float`) fails with the invalid-size message below, using `repr` of the value.

`min` and `max` are integers in bytes, inclusive. A converted value `v` fails if `min is not None and v < min` or `max is not None and v > max`.

## 3. Errors

All failures raise `click.BadParameter` through `self.fail`. Through a command this is a usage error with exit code 2, and the output ends with `Error: Invalid value for '--opt': <message>` (or the argument equivalent).

Messages:
- Invalid text (unknown unit, malformed number, empty or whitespace-only string, negative value, non-str/int input): `{value!r} is not a valid size.` Here `value` is the original input, not stripped. Examples: `"'-1MB' is not a valid size."`, `"'5XB' is not a valid size."`, `"'' is not a valid size."`, `"'abc' is not a valid size."`. Negative text such as `-1MB` and `-0` is always invalid. Negative `int` inputs are not parsed, so they pass through, but are still subject to `min`/`max`.
- Below minimum: `{converted} is below the minimum of {min} bytes.` Example with `min=1000`: input `"1B"` -> `"1 is below the minimum of 1000 bytes."`. The first number is the converted byte count, the second is `self.min`.
- Above maximum: `{converted} is above the maximum of {max} bytes.` Example with `max=1000`: input `"2KB"` -> `"2000 is above the maximum of 1000 bytes."`.

If both bounds are violated (only possible when min > max) the minimum message is used. Construction does not validate min against max.

## 4. Edge cases and interactions

- `to_info_dict()` returns `{"param_type": "ByteSize", "name": "bytesize", "binary": <bool>, "min": <int|None>, "max": <int|None>}`.
- `default="10MB"` on an option is converted through the type (value 10000000). An int default passes through unchanged. A default is validated like any other value.
- `multiple=True` and `nargs>1` convert each item independently. `required=True` and missing-value behaviour are unchanged. When the value is `None`, the result is `None`.
- Prompts work (convert is valid with `param=None` and `ctx=None`).
- Environment variables are converted as strings in the same way.
- Unit matching is exact after case-folding: `"1 K"`, `"1KBB"`, `"1kib "` is valid (trailing whitespace is stripped), `"1 K B"` is not.
- Repeated use of the same instance is stateless.
- `convert_type` and type inference are not changed: `ByteSize` is never guessed.

## 5. Non-goals

No formatting of bytes back into human-readable text, no `ByteSize` constants, no support for bit units (`b`, `Kb`), no units above TB (PB, EB), no localization of units, no shell completion, no clamping, no exclusive bounds, no string-valued min/max bounds, no new command-line flags, no changes to other types.

## 6. Backwards compatibility

No existing public function, type, `to_info_dict` output, help text, repr or error message changes for code that does not use `ByteSize`. The new `binary`, `min` and `max` keys appear only in the `to_info_dict` of a `ByteSize` instance. All existing tests must keep passing.

## 7. Documentation and changelog

`docs/parameter-types.md` gains a ByteSize section and listing entry. `docs/api.md` gains an `autoclass:: ByteSize` entry under Types. `CHANGES.md` gets a new entry mentioning `{class}\`ByteSize\``. The class docstring carries a `versionadded` note.
