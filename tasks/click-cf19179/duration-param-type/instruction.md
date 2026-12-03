# Add a `click.Duration` parameter type

Command line tools often need a length of time, such as a timeout or a retry delay. Today users have to take a plain number and guess the unit, or write their own conversion. Add a built-in parameter type to click that accepts human readable durations and gives the command a number of seconds.

## Behaviour

Add a parameter type class `Duration` to `click.types` and export it from the top-level `click` package, next to the existing `click.DateTime`, so both `click.Duration` and `click.types.Duration` work. It is used the same way as other parameter types, for example `@click.option("--timeout", type=click.Duration())`.

**Result.** The converted value is the total length of time in seconds, always returned as a `float`.

**Accepted text.** A duration is one or more `<number><unit>` segments written back to back with no spaces between them:

- A number is one or more digits, optionally followed by a decimal point and one or more digits (`5`, `1.5`).
- The units are `s` (seconds), `m` (minutes, 60 seconds), `h` (hours, 3600 seconds) and `d` (days, 86400 seconds). Units are lower case only.
- Segments are added together, may be written in any order, and each unit may be used at most once. `1h30m` is 5400.0 seconds, `30m1h` is the same, `1.5h` is 5400.0, `1d2h3m4s` is 93784.0.
- A number with no unit at all is a number of seconds: `90` is 90.0. Plain numbers must still follow the number format above, so `1e3`, `.5`, `1.`, `nan` and `inf` are not valid.
- Whitespace before and after the whole text is ignored. Whitespace anywhere inside it makes the text invalid (`1 h`, `1h 30m`).
- Negative values and an empty or blank string are invalid, as is any text that is not made up of the segments above (`abc`, `5x`, `5S`, `1h30`, `1h1h`).

**Values that are already numbers.** If the value passed in is an `int` or `float` (for example `default=15`), it is taken as a number of seconds and returned as a `float`. A negative number is invalid.

**Errors.** For invalid input the type fails the same way other click parameter types do, raising `click.BadParameter` with the message `<value> is not a valid duration.`, where `<value>` is the offending text shown with `repr` (the whitespace-stripped text for strings). On a command line this produces the usual usage error and exit code 2, for example `Invalid value for '--timeout': '5x' is not a valid duration.`

**Other details.**

- The type's `name` is `"duration"`, so help output shows the placeholder `DURATION` (for example `--timeout DURATION`) and `to_info_dict()` returns `{"param_type": "Duration", "name": "duration"}`.
- A string default such as `default="2m"` is converted like any other input, giving `120.0`.
- Existing behaviour of every other parameter type must not change.
