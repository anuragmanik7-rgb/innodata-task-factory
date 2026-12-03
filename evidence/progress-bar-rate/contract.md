# Contract: throughput (rate) segment in `click.progressbar`

## 1. New public names

No new top-level name is exported. `src/click/__init__.py` does not change.

### 1.1 `click.progressbar(...)`, two new keyword arguments
- `show_rate: bool = False`
- `rate_unit: str = ""`

Both are accepted as keywords in every overload of `progressbar`. Everything else about the signature is unchanged. Both are plain pass-throughs to the `ProgressBar` constructor. No validation or coercion is done: `show_rate` is used for its truthiness and `rate_unit` is used as given.

### 1.2 `click._termui_impl.ProgressBar`
- The constructor accepts the same two keywords with the same defaults, `show_rate=False` and `rate_unit=""`.
- Instance attributes `show_rate` and `rate_unit` hold the given values. They may be reassigned after construction, and the new value is used by the next render.
- New method `format_rate(self) -> str`, specified below.

## 2. Behaviour

### 2.1 `ProgressBar.format_rate()`
It returns a `str` and never raises for any state of `avg`, `pos` and `length`. The result is computed as follows:
1. It returns `""` if `self.pos == 0`.
2. It returns `""` if `self.time_per_iteration` is not greater than 0. This covers an empty `avg`, and `avg` values that average to 0.
3. Otherwise `rate = 1 / self.time_per_iteration`, in items per second.
   - With an empty `rate_unit` the result is `"%.1f/s" % rate`.
   - With a non-empty `rate_unit` the result is `"%.1f %s/s" % (rate, rate_unit)`.
   - There is exactly one space between the number and the unit, and only when the unit is non-empty.
   - The number is the usual one-decimal rounding of Python's `%.1f` formatting.

The result does not depend on `start`, `last_eta`, wall-clock time, `length`, `eta_known` or `finished`. Tests control it by setting `pos` and `avg`.

Examples:
- `pos=3, avg=[0.5]` gives `"2.0/s"`.
- `pos=3, avg=[0.25, 0.75]` gives `"2.0/s"` (the mean is 0.5).
- `pos=3, avg=[1/3], rate_unit="KB"` gives `"3.0 KB/s"`.
- `pos=1, avg=[0.08]` gives `"12.5/s"`.
- `pos=1, avg=[100.0]` gives `"0.0/s"`. A tiny rate is still shown.
- `pos=0, avg=[0.5]` gives `""`.
- `pos=5, avg=[]` gives `""`.
- `pos=5, avg=[0.0]` gives `""`.

### 2.2 Info line (`format_progress_line`)
The info bits are joined with `info_sep`, in this order:

1. position (`show_pos`)
2. **rate (new)**
3. percent
4. eta
5. the `item_show_func` output

The rate bit is added only when `show_rate` is truthy and `format_rate()` returns a non-empty string. When `format_rate()` returns `""` the bit is omitted entirely. There is no empty bit and no extra separator.

Example: `show_pos=True`, `length=10`, `bar_template="%(info)s"`, default `info_sep`, `eta_known=False`, `pos=4`, `avg=[0.5]`. The line is `"4/10  2.0/s"`.

Example: the same bar with `show_pos=False` and the default percent. The line is `"40%  2.0/s"`? No: the rate comes before the percent, so it is `"2.0/s  40%"`.

Example: with `eta_known=True` and `show_eta=True`, a bar showing pos, percent and eta reads `"4/10  2.0/s  ...eta"`, where the eta bit follows the rate and percent bits.

### 2.3 Other cases
- The feature is independent of `show_eta`, `show_percent` and `show_pos`. The rate appears even when they are all off.
- It works for bars with no length. `format_rate` and the rate segment do not require `length`.
- Finished bar: the rate bit is still shown after `finish()` or after `pos` reaches `length`. `finish()` does not clear `avg`, so the last computed rate stays. The eta bit is still hidden for a finished bar, as today.
- Hidden bar (`hidden=True`): nothing is rendered or written, as today.
- Non-tty file: only the label is echoed once, as today. No rate text appears.
- `rate_unit` has no effect when `show_rate` is false. `format_rate()` itself still honours `rate_unit`, because it is a method on the bar, but the info line never contains the rate.
- Repeated renders re-evaluate the rate each time. The existing rule that a line identical to the previous one is not re-written is unchanged.
- Because `avg` is only updated by the existing logic (at most once per second in `make_step`), the segment appears only after that logic has recorded data. This is not changed.

## 3. Errors
No new error or usage messages, exceptions or exit codes.

## 4. Non-goals
- No moving or windowed rate algorithm. The rate is exactly 1 divided by the existing `time_per_iteration`.
- No automatic unit scaling (no KB to MB conversion) and no `/min` or other time bases.
- No localisation of the `/s` text.
- No change to how `avg`, `start`, `last_eta` or `make_step` are computed.
- No new CLI flag and no new top-level export.
- No change to `bar_template` placeholders. The rate lives only in `%(info)s`.

## 5. Backwards compatibility
- With `show_rate` left at its default, every rendered line, and every existing method and attribute behaviour of `ProgressBar` and `progressbar`, is byte-for-byte unchanged.
- Existing positional-argument usage of `progressbar` and of `ProgressBar` is unaffected.
- Existing tests must pass unmodified.

## 6. Documentation
- Add a short subsection on the rate display to the progress bar section of `docs/utils.md`. Include a `show_rate=True, rate_unit="KB"` example.
- Document both new parameters in the `progressbar` docstring, with a `versionadded` note.
- Add a `CHANGES.md` entry in a new unreleased section above the 8.5.1 section.