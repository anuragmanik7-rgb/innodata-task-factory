# Contract: `click.echo_table`

## 1. New public names

Only one new public name is added.

### `click.echo_table`

Defined in `src/click/termui.py` and re-exported in `src/click/__init__.py` as `from .termui import echo_table as echo_table`. The re-export is placed before `echo_via_pager` to keep the list alphabetical.

```python
def echo_table(
    rows: cabc.Iterable[cabc.Sequence[t.Any]],
    headers: cabc.Sequence[str] | None = None,
    align: cabc.Sequence[str] | None = None,
    sep: str = "  ",
    file: t.IO[t.Any] | None = None,
    err: bool = False,
    color: bool | None = None,
) -> None:
```

- All parameters may be passed positionally in the order above, or by keyword. Tests will use keywords for everything except `rows`.
- The return value is always `None`.
- No new class, exception type, command-line flag, decorator or attribute is added. `ValueError` is the only exception raised.
- The function has a docstring with `:param` entries and a `.. versionadded:: 8.6.0` marker.

## 2. Behaviour

### Algorithm (normative)

1. **Validate `align`.** If `align` is not `None`, every entry is checked, including entries beyond the column count. An entry is valid only if it is exactly one of the strings `"left"`, `"right"`, `"center"` (case-sensitive; no abbreviations, no surrounding whitespace). The first invalid entry, in order, raises `ValueError(f"Invalid alignment {entry!r}.")`. Examples:
   - `"Invalid alignment 'x'."`
   - `"Invalid alignment 'Left'."`
   - `"Invalid alignment 3."`

   Validation happens before anything is written, even when there is nothing to print. If `align` is a plain `str` it is iterated as a sequence of characters, so `align="right"` raises `"Invalid alignment 'r'."`. This is not special-cased.
2. **Materialise the input.** Convert `rows` to a list of lists, so a generator is consumed exactly once. Every cell, including header cells, is converted with `str()`. `None` becomes `"None"` and `3` becomes `"3"`. Rows that are `str` are not special-cased; they are iterated as characters.
3. **Treat empty headers as no headers.** `headers=None` and `headers=[]` both mean "no headers".
4. **Compute the column count.** `ncols = max(len(headers) if headers else 0, max(len(row) for row in rows) if rows else 0)`. If `ncols == 0`, write nothing and return. This covers `rows=[]` with no headers, and `rows=[[], ()]` with no headers.
5. **Pad to the column count.** Every row, and the header row if present, is padded on the right with `""` cells up to `ncols`. A row longer than `headers` is allowed, and the header row gets empty header cells for the extra columns.
6. **Compute column widths.** `width[i]` is the maximum visible width in column `i` over the header cell (if any) and all row cells. Visible width of a string is `len(strip_ansi(s))`, so ANSI escape sequences are ignored. Wide or East-Asian characters count as 1.
7. **Pad each cell.** `pad = width[i] - visible_width(cell)` is applied per column according to that column's alignment. Alignment for column `i` is `align[i]` if `align` is not `None` and `i < len(align)`, otherwise `"left"`. Entries of `align` beyond `ncols` are ignored after validation.
   - `left`: `cell + " " * pad`
   - `right`: `" " * pad + cell`
   - `center`: `" " * (pad // 2) + cell + " " * (pad - pad // 2)`. When `pad` is odd, the extra space goes on the right.
   - The original cell string, including its ANSI codes, is kept intact; only spaces are added outside it.
8. **Build lines.**
   - Join the padded cells of a row with `sep`, then call `.rstrip()` on the whole line. This removes all trailing whitespace, including padding of the last column and any trailing whitespace characters at the end of the last cell. A line that becomes empty is still emitted as an empty line.
   - The header line uses the same alignment and padding as data rows.
   - If headers are present, the header line is followed by a rule line. The rule line is `sep.join("-" * width[i] for i in range(ncols))`, then `.rstrip()` is applied. The rule is not aligned or padded. A column of width 0 contributes an empty string, with no minimum width.
   - Data rows follow in input order. Rows are never sorted or de-duplicated.
9. **Write the output.** Every line is written with `echo(line, file=file, err=err, color=color)`, one `echo` call per line, using the default `nl=True`. All lines are built before the first one is written, so a failure cannot leave partial output.

`sep` may be any string, including `""`. Its length is not subject to any validation.

### Examples

`echo_table([["a", "bb"], ["ccc", "d"]])` writes (`.` marks nothing; there is no trailing whitespace):
```
a    bb
ccc  d
```

`echo_table([["apple", 3], ["fig", 12]], headers=["Name", "Qty"], align=["left", "right"])` writes:
```
Name   Qty
-----  ---
apple    3
fig     12
```

`echo_table([["a"], ["abcd"]], align=["center"])` writes:
```
 a
abcd
```
The first line is a space followed by `a`: `pad` is 3, so 1 space goes left and 2 go right, and the right-hand 2 are stripped.

`echo_table([["a", "b", "c"], ["d"]])` writes:
```
a  b  c
d
```

`echo_table([["a", "b"], ["c", "d"]], sep=" | ")` writes:
```
a | b
c | d
```

`echo_table([["x", None]])` writes `x  None`.

`echo_table([], headers=["A", "BB"])` writes two lines: `A  BB` and `-  --`.

`echo_table([[click.style("ab", fg="red"), "x"], ["abcd", "y"]], color=True)` pads the first cell by 2 spaces, not by 2 plus the escape-code length, and keeps the escape codes in the output. With `color=False` the escape codes are removed from the output; the alignment is identical because widths are computed on visible text regardless of `color`. With `color=None`, the normal `echo` auto-detection applies; under `CliRunner` the codes are stripped.

`err=True` sends everything to stderr; `file=` sends it to the given stream, with the same semantics as `echo`.

## 3. Errors

| Condition | Exception | Message | Exit code |
|---|---|---|---|
| Invalid `align` entry | `ValueError` | `Invalid alignment {entry!r}.` (e.g. `Invalid alignment 'x'.`) | n/a (plain exception, not a `ClickException`; inside a command it propagates like any exception) |

No other errors are defined. A non-iterable `rows` or a non-sequence row raises whatever Python raises naturally and is not tested.

## 4. Edge cases

- Empty `rows` with no headers prints nothing. Empty `rows` with headers prints the header line and the rule line.
- Repeated calls are independent; there is no state.
- A generator for `rows` works.
- `headers` shorter than the widest row: the missing header cells are empty, the headers are still printed, and the rule covers all columns.
- `headers` longer than every row: rows are padded with empty cells and the table has `len(headers)` columns.
- `align` shorter than the column count: the remaining columns are `left`. `align` longer than the column count is allowed, but every entry must still be valid.
- `align` values are case-sensitive: `"Right"` is invalid.
- A cell that is an empty string is fine. A row consisting only of empty cells yields an empty line (not skipped).
- Cells containing newlines or tabs get no special handling; the string is measured with `len(strip_ansi(s))` and emitted as-is. Behaviour with such cells is not tested.
- Interaction with existing features: the function is standalone. It does not touch parameters, envvars, defaults, `required`, `multiple`, help output, shell completion or `to_info_dict`, and nothing about those changes. It is safe to call inside a command under `CliRunner`.
- It emits no warnings.

## 5. Non-goals

- No borders, box drawing, or column separators other than `sep`.
- No truncation, wrapping, or terminal-width detection.
- No East-Asian wide-character width handling.
- No per-cell styling options.
- No sorting or row limits.
- No streaming: rows are fully materialised first.
- No dict or object rows, and no column-name selection.
- No numeric formatting.
- No new `Command`, `Group` or `Context` integration, and no help-formatter changes.
- No new exceptions.
- No return value.

## 6. Backwards compatibility

- All existing functions in `termui.py` and all existing exports in `click/__init__.py` are unchanged.
- `echo`, `style`, `unstyle` and `secho` keep their behaviour.
- The existing test suite must continue to pass unmodified.
- The only changes to existing code are the new function in `termui.py` and the added export line.

## 7. Docs and changelog

- `docs/utils.md` gets a new section `## Printing Tables`, placed after the ANSI Colors section and before Pager Support. It describes `{func}`echo_table``, shows a short example with headers and `align`, and has a `versionadded` 8.6.0 marker.
- `CHANGES.md` gets a new top section `## Version 8.6.0` with the line `Unreleased`, followed by the entry: ``- Add {func}`echo_table` to print rows as an aligned, ANSI-aware table with optional headers and per-column alignment.``
