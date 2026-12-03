# Contract: `click.Duration` parameter type

## 1. New public names

- `click.types.Duration` (also exported as `click.Duration`): a class, subclass of `click.ParamType`. It converts to `datetime.timedelta`.
  - `Duration(max: datetime.timedelta | None = None)`. `max` may be passed positionally or as a keyword. It is exposed as the instance attribute `max`, default `None`.
  - Class attribute `name = "duration"`.
  - `get_metavar(param, ctx)` returns the string `"DURATION"` (no brackets).
  - `convert(value, param, ctx) -> datetime.timedelta`.
  - `to_info_dict()` returns `{"param_type": "Duration", "name": "duration", "max": <timedelta or None>}`. The `max` key appears only in the info dict of this type.
  - `repr(Duration())` is `"Duration"`.
- No other new public names. `click.types.Duration` must be listed in the `click` package exports.

## 2. Accepted syntax and normal behaviour

A string value is a duration if it is one or more segments, concatenated with no separators or whitespace. Each segment is `<digits><unit>`.

- `<digits>` is one or more ASCII digits 0-9 forming a non-negative integer. Leading zeros are allowed. There is no sign or decimal point.
- `<unit>` is one lowercase letter: `w` = 7 days, `d` = 1 day, `h` = 1 hour, `m` = 1 minute, `s` = 1 second.
- Units must appear in strictly descending order of size (w, d, h, m, s), and each unit may appear at most once. Any subset of units is allowed, as long as the order is respected.
- The result is the exact sum of all segments as a `timedelta`, with no floating-point error.
- Surrounding whitespace in the string is not stripped; it is invalid.

Examples:
- `"90s"` -> `timedelta(seconds=90)`
- `"1h30m"` -> `timedelta(seconds=5400)`
- `"1w2d"` -> `timedelta(days=9)`
- `"2d4h"` -> `timedelta(days=2, hours=4)`
- `"0s"` -> `timedelta(0)` (accepted)
- `"1w1d1h1m1s"` -> `timedelta(days=8, hours=1, minutes=1, seconds=1)`
- A `timedelta` input passes through unchanged. If `max` is set, it is still checked against `max`.
- `None` is handled by the base class and gives `None`.

## 3. Errors

All failures raise `click.BadParameter` through the usual mechanism. On the command line this gives a usage error with exit code 2, and the message format is `Error: Invalid value for '--opt': <message>`. When the type is called directly, the exception's `message` is the text below.

- Any malformed input: `'<value>' is not a valid duration.`, where `<value>` is the `repr` of the input string. For example, `"'30m1h' is not a valid duration."`. Malformed input covers:
  - wrong order (`"30m1h"`)
  - duplicate unit (`"1h1h"`)
  - empty string (`""`)
  - uppercase units (`"1H"`)
  - unknown units (`"5x"`)
  - signs, decimals or whitespace (`"-1h"`, `"1.5h"`, `" 1h"`)
  - a unit without digits (`"h"`)
  - trailing junk (`"1h30"`)
- A bare number with no unit, such as `"45"`: `'45' is not a valid duration (unit required).`. This message applies only when the entire string consists of ASCII digits. The text `unit required` must appear.
- Input that is neither a string nor a `timedelta` (for example an `int`) fails with the generic message `'<repr>' is not a valid duration.`.
- `max` exceeded: `'<value>' exceeds the maximum duration of <max_text>.`, where `<value>` is the `repr` of the original input (for a `timedelta` input, the `repr` of that timedelta; for a string, the string) and `<max_text>` is the canonical formatting of `max`. A value equal to `max` is accepted. Example: `Duration(max=timedelta(days=1))` with `"2d"` gives `"'2d' exceeds the maximum duration of 1d."`.

### Canonical formatting of `max`

Break the total into whole weeks, days, hours, minutes and seconds (the total is always a whole number of seconds or fractional). Emit each non-zero component, in descending order, as `<n><unit>` with no separators. Zero total gives `0s`. Weeks are used, so 9 days is `1w2d`, and 1 day is `1d`. Any sub-second part of `max` is discarded (truncated toward zero) in the text only. The comparison itself uses the exact `max`. A negative `max` is formatted as `-` followed by the format of its absolute value, and is not otherwise specially handled.

## 4. Edge cases and interactions

- Case-sensitive: only lowercase units are valid.
- Large numbers are accepted. If the sum overflows `timedelta`, the result is the standard `BadParameter` with `'<value>' is not a valid duration.`.
- Used with `multiple=True`, `nargs`, `default`, `envvar` and prompts: each value is converted independently. A `default` given as a string is converted; a `timedelta` default passes through.
- Help output: for an option with `type=click.Duration()` and no explicit metavar, the usage line and help show `DURATION`, e.g. `--wait DURATION`.
- `convert` works with `param=None` and `ctx=None`.
- `Duration` is not inferred automatically from a `timedelta` default. The existing inference table is unchanged.

## 5. Non-goals

- No fractional numbers, signs, whitespace or separators between segments.
- No months, years or milliseconds.
- No `min` parameter.
- No shell completion.
- No `ISO 8601` durations.
- No localisation of the unit letters.
- No exported module-level singleton instance.
- No change to type inference from defaults.

## 6. Backwards compatibility

All existing behaviour, help text, reprs, error messages and `to_info_dict` outputs of existing types are unchanged. The `max` key exists only in `Duration.to_info_dict()`.

## 7. Documentation

`docs/parameter-types.md` gets a `Duration` entry in the built-in types listing. `CHANGES.md` gets a new entry in the top (unreleased/current) section announcing `click.Duration`.