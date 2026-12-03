# Contract: `click.echo_table`

## 1. New public names

Exactly one new public name: `echo_table`, defined in `src/click/termui.py` and re-exported in `src/click/__init__.py` as `from .termui import echo_table as echo_table`. The re-export goes between `confirm` and `echo_via_pager`, which keeps the block alphabetical. No other public name is added. Private helpers are allowed but must start with `_`, must not clash with any existing name in `termui.py`, and must not be exported.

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

- All parameters may be passed positionally in the order above or by keyword.
- The return value is always `None`.
- The docstring carries `.. versionadded:: 8.6.0`.

## 2. Behaviour

The function runs in this order:

1. **Validate `align`** (see section 3). Validation happens before anything is consumed or written.
2. **Materialise the rows.** `body = [list(row) for row in rows]`, so generators and any iterable rows work. `rows` is consumed exactly once.
3. **Build the header cells.** If `headers` is not `None` and `len(headers) > 0`, the header cells are `[str(h) for h in headers]`. Otherwise there is no header line.
4. **Count the columns.** `ncols = max(len(header cells) if present else 0, max(len(r) for r in body) if body else 0)`.
5. **Pad with empty cells.** Every row, and the header cells if present, is padded with `""` up to `ncols`.
6. **Convert cells.** Each body cell is converted with `str(cell)`. `None` becomes `"None"`, and `1` becomes `"1"`.
7. **Compute column widths.** The width of a column is the maximum of `len(strip_ansi(cell))` over its header cell and body cells. `strip_ansi` is the already-imported `click._compat.strip_ansi`.
   - Width is the number of code points of the ANSI-stripped text.
   - East-Asian wide characters are not treated specially.
   - Newlines or tabs inside cells are not treated specially.
   - Width is computed from visible text regardless of whether `color` will strip the codes at output time.
8. **Pad each cell** to its column width, with `pad = width - visible_len(cell)`:
   - `"left"`: `cell + " " * pad`.
   - `"right"`: `" " * pad + cell`.
   - `"center"`: `" " * (pad // 2) + cell + " " * (pad - pad // 2)`. The extra space goes on the right when `pad` is odd.
   - The alignment of column `i` is `align[i]` if `align is not None and i < len(align)`, else `"left"`.
   - Entries of `align` beyond `ncols` are ignored but still validated.
9. **Build the lines.** Each line is `sep.join(padded cells)` followed by `.rstrip()`, a plain `str.rstrip()` with no arguments, applied to the whole line.
   - Leading whitespace is kept, so right-aligned columns keep their left padding.
   - Whitespace inside a styled cell that is followed by a reset code is not trailing, so it is kept.
10. **Emit the lines in order.** Each line is written with `echo(line, file=file, err=err, color=color)`, one `echo` call per line, which appends a newline.
    - If headers are present, the header line comes first, then the rule line, then the body rows.
    - The rule line is `sep.join("-" * width for each column)`, then `.rstrip()`. The rule ignores alignment.
    - A column whose width is 0 contributes an empty string between separators.

`file`, `err` and `color` follow `click.echo` semantics exactly, because they are passed straight through:
- `err=True` writes to stderr.
- An explicit `file` takes precedence over `err`.
- `color=False` strips ANSI codes from the output.
- `color=True` keeps them.
- `color=None` autodetects, so under `CliRunner` or a pipe the codes are stripped.

### Examples

`rows=[["a", "bb"], ["ccc", "d"]]` outputs:
```
a    bb
ccc  d
```

`rows=[["apple", 3], ["fig", 12]], headers=["Name", "Qty"], align=["left", "right"]` outputs the lines below. Whitespace is exact: the 2nd and 4th lines have 4 spaces between `apple` and `3`, and the 5th has 5 spaces between `fig` and `12`:
```
Name   Qty
-----  ---
apple    3
fig     12
```

`rows=[["abcd"], ["a"], ["ab"]], align=["center"]` outputs the lines below. The 2nd line is `" a"` (pad 3, one space left, two right, then stripped). The 3rd line is `" ab"` (pad 2, one space left, one right, then stripped):
```
abcd
 a
 ab
```

`rows=[["a", "b"]], sep=" | "` outputs `a | b`.

`rows=[["x"], ["y", "z"]]` pads the short row with an empty cell. The output is `x` and `y  z`, and the first line has no trailing whitespace.

`rows=[[click.style("ab", fg="red"), "c"], ["abcd", "e"]], color=False` outputs `ab    c` and `abcd  e`. The styled cell is measured as width 2.

`rows=[[None, 1]]` outputs `None  1`.

## 3. Errors

- An invalid alignment raises `ValueError` with message `f"Invalid alignment {value!r}."`. For `align=["left", "x"]` this is `Invalid alignment 'x'.` (exact, including the period).
- Entries are compared case-sensitively against exactly `"left"`, `"right"` and `"center"`. `"Left"` is therefore invalid and gives `Invalid alignment 'Left'.`.
- Non-string entries are invalid too. `None` gives `Invalid alignment None.`.
- The first invalid entry in `align` order is reported.
- Validation happens before any output is written, so nothing is printed when it fails.
- The exception is a plain `ValueError`, not a `ClickException`. No exit code is involved.
- No other errors are introduced. Exceptions from `str(cell)` propagate.

## 4. Edge cases

- `rows` empty and no headers: prints nothing.
- `rows` empty with non-empty `headers`: prints the header line and the rule line only.
- `headers=None` or `headers=[]`: no header or rule line.
- `headers` shorter than the widest row: missing header cells are empty strings, and the rule is still printed for every column.
- `headers` longer than every row: the rows are padded with empty cells.
- A row longer than `headers` is allowed. The extra columns have empty header cells.
- `rows=[[]]` with no headers: `ncols` is 0 and one empty line is printed per empty row (`echo("")` writes `"\n"`).
- `sep=""` is allowed. `sep` is used as-is, including in the rule line.
- `align` shorter than `ncols`: remaining columns are `"left"`.
- `align=None`: all columns are `"left"`.
- Repeated calls are independent. No state is kept.
- A `str` passed as a row is iterated by character. It is not special-cased.
- Cells are never truncated or wrapped, and the terminal width is never consulted.
- Interaction with existing click features:
  - It has no connection to params, envvars, `required`, `multiple`, `to_info_dict`, help output or shell completion.
  - It works inside and outside a click context.
  - Under `CliRunner` the output is captured like `echo` output.

## 5. Non-goals

- No box-drawing or borders, and no column wrapping, truncation or `max_width`.
- No per-column styling and no header styling.
- No wide-character or emoji width handling.
- No sorting, no `nl` parameter and no returning the table as a string.
- No `Command`, `Option` or decorator integration.
- No locale or gettext of any message, since the error message is not translated.

## 6. Backwards compatibility

- No existing function, class, `to_info_dict()` output, help text, repr or error message changes.
- The only edits to library code are the new function in `termui.py` and the one re-export line in `__init__.py`.
- `termui.py` must not change the behaviour of existing functions.
- All existing tests must keep passing and must not trigger warnings.

## 7. Docs and changelog

- `docs/utils.md` gets a new section titled `## Printing Tables`, placed after the ANSI Colors section and before Pager Support. It has a `{versionadded} 8.6.0` block, a short example using `click.echo_table` with `headers` and `align`, and an explanation that ANSI codes do not count towards width. It references `{func}`echo_table``.
- `CHANGES.md` gets a new top section `## Version 8.6.0` with the line `Unreleased` and a bullet: `- Add {func}`echo_table` to print rows as an aligned, ANSI-aware table with optional headers and per-column alignment.`. The existing 8.5.1 section stays below it unchanged.