Add a ByteSize parameter type for human-readable byte sizes

Command line tools often take sizes such as `--max-upload 10MB` or `--cache 512KiB`. Today every program has to write its own parser on top of `click.INT` or a custom `ParamType`, and each one handles units, case, decimal vs. binary multiples and error messages differently. Click should ship a ready-made type that converts such strings into an exact integer number of bytes.

Add `click.ByteSize`, a parameter type whose converted value is an `int` byte count. It accepts a decimal number with an optional unit, can enforce inclusive integer bounds, and reports problems through the usual `click.BadParameter` machinery.

## Requirements

- New class `click.types.ByteSize(ParamType[int])`, re-exported as `click.ByteSize` (listed in `click/__init__.py` like the other types). Signature: `ByteSize(min: int | None = None, max: int | None = None, binary: bool = False)`. Arguments may be positional or keyword. They are stored unchanged as the attributes `min`, `max`, `binary`; the constructor does no validation. `min` and `max` are plain byte counts, not size strings. The class attribute `name` is `"bytesize"`. No `BYTESIZE` singleton, and `convert_type` never infers this type.
- String syntax: optional surrounding whitespace; a number made of ASCII digits with an optional fractional part (`.` followed by at least one digit; leading zeros allowed); optional whitespace (any run) between number and unit; then an optional unit. No sign, exponent, underscores, separators, or non-ASCII digits; `".5"`, `"5."`, `"1e3"`, `"+5"`, `"1 .5"` are invalid. Empty or whitespace-only strings are invalid.
- Units are case-insensitive: `B`; `KB MB GB TB` (powers of 1000); `KiB MiB GiB TiB` (powers of 1024); and bare `K M G T`, which mean powers of 1024 when `binary=True` and powers of 1000 otherwise. No unit means bytes. `binary` affects only the bare single-letter units. Other units (`PB`, `Ki`, `ib`, `KBB`, `5 K B`) are invalid.
- The result is computed exactly (no floating point) and truncated toward zero, with no upper limit: `"1.15KB"` is 1150, `"0.1KB"` is 100, `"1.5B"` is 1, `"0.9"` is 0, `"9007199254740993"` stays exact.
- Non-string input: an `int` is returned unchanged (never reinterpreted, no negativity check) but bounds still apply. Any other non-`str` value (float, bytes, list...) fails as invalid, using `str(value)` in the message. `None` behaves as for every other type.
- Bounds are inclusive, checked on the final truncated integer, minimum first and then maximum. A `None` bound is unbounded.
- `convert(value, None, None)` works with identical results and failures.
- `get_metavar(param, ctx)` always returns `"SIZE"`, so help shows `--size SIZE`.
- `to_info_dict()` returns the base info plus `min`, `max`, `binary`. For example `ByteSize(min=1, max=2, binary=True).to_info_dict()` equals `{"param_type": "ByteSize", "name": "bytesize", "min": 1, "max": 2, "binary": True}`.
- Failures use `self.fail` (so `click.BadParameter`, exit code 2 under a command), with messages wrapped in the same gettext helper used elsewhere in `types.py`:
  - invalid: `'{value}' is not a valid byte size.` where value is the original, unstripped `str(value)` in literal single quotes (no repr/escaping). Negative strings such as `"-5KB"` are simply invalid; bounds are not consulted.
  - below min: `{bytes} bytes is less than the minimum of {min} bytes.`
  - above max: `{bytes} bytes is greater than the maximum of {max} bytes.`
  
  "bytes" is always plural. Numbers are decimal integers.
- Interactions: string defaults are converted like command-line text (`default="10KB"` gives 10000); int defaults pass through and are bounds-checked. Env var values are converted like command-line text; for `multiple=True` or `nargs>1` the default whitespace splitting applies, so `"5 MB"` becomes two items. Each item of `multiple`/`nargs` is converted independently, the first failure raising. `required=True`, missing-value messages and shell completion (no completions) are unchanged from the base class.
- Creating or using the type must not emit any warnings, and must not add new module-level standard library imports to `types.py`.

## Example

```python
@click.command()
@click.option("--size", type=click.ByteSize(min=1, max=10 * 1024**2, binary=True))
def cli(size):
    click.echo(size)
```

```
$ cli --size 2k          -> 2048
$ cli --size "1.5 MiB"   -> 1572864
$ cli --size abc         -> Error: Invalid value for '--size': 'abc' is not a valid byte size.   (exit 2)
```

## Constraints

- Do not modify or delete existing tests; all existing behaviour, output and messages stay unchanged for code not using `ByteSize`.
- Keep the change focused and follow the project's typed style.
- Docs: add a short "ByteSize" example section to `docs/parameter-types.md` and an `autoclass:: ByteSize` entry in the built-in types list between `Choice` and `DateTime`. The class docstring includes `.. versionadded:: 8.6.0`.
- `CHANGES.md`: add a `## Version 8.6.0` section marked `Unreleased` above `## Version 8.5.1`, with one bullet beginning ``Add {class}`ByteSize` `` describing the type.
