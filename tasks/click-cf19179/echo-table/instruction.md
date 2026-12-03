Add click.echo_table to print rows as an aligned text table

Click has `echo`, `style` and `secho` for output, but no helper for the common case of printing tabular data from a command. Authors end up hand-rolling column-width code, and it usually breaks when cells contain ANSI styling, because escape codes inflate the apparent length of a string. This request adds a small, standalone helper, `click.echo_table`, which aligns columns using visible width (ANSI codes ignored) and prints the result through `echo`.

## Requirements

### New public name

Add `echo_table` to `click.termui` and re-export it from `click/__init__.py` as `click.echo_table`. In the import list it goes before `echo_via_pager`. Signature:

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

It always returns `None`. All parameters can be passed positionally in this order or by keyword. The docstring needs `:param` entries and a `.. versionadded:: 8.6.0` marker. No new classes, exceptions, flags or decorators are added. The only exception this function raises itself is `ValueError`.

### Behaviour, in this order

1. **Validate `align`.** If `align` is not `None`, check every entry, including entries beyond the number of columns. An entry is valid only if it is exactly one of the strings `"left"`, `"right"`, `"center"` (case-sensitive, no abbreviations, no surrounding whitespace). The first invalid entry, in order, raises `ValueError` with the message `Invalid alignment {entry!r}.`, for example `Invalid alignment 'x'.`, `Invalid alignment 'Left'.`, `Invalid alignment ' left'.` or `Invalid alignment 3.`. Validation happens before anything is written, even when there is nothing to print. A plain `str` for `align` is simply iterated as characters and is not special-cased, so `align="right"` raises `Invalid alignment 'r'.`.
2. **Materialise the input.** Convert `rows` to a list of lists, so a generator is consumed exactly once. Every cell, header cells included, is converted with `str()`, so `None` becomes `"None"` and `3` becomes `"3"`. Rows that are strings are not special-cased.
3. **Empty headers mean no headers.** `headers=None` and `headers=[]` behave the same.
4. **Column count** is the larger of the number of headers (0 if none) and the length of the longest row (0 if there are no rows). If it is 0, write nothing and return. This covers `rows=[]` without headers and `rows=[[], ()]` without headers.
5. **Pad to the column count.** Every row, and the header row if present, is padded on the right with `""` cells up to the column count. A row longer than `headers` is allowed: the header row gets empty header cells for the extra columns and is still printed.
6. **Column widths.** The width of a column is the maximum visible width over its header cell (if any) and all its row cells. Visible width is the length of the string after ANSI escape sequences are removed (`strip_ansi`). Wide or East-Asian characters count as 1. Widths are computed on visible text regardless of the `color` argument.
7. **Pad each cell** by `pad = width - visible_width(cell)` according to the column's alignment. The alignment of column `i` is `align[i]` if `align` is given and `i < len(align)`, otherwise `"left"`. Extra `align` entries beyond the column count are ignored (after validation).
   - `left`: the cell followed by `pad` spaces.
   - `right`: `pad` spaces followed by the cell.
   - `center`: `pad // 2` spaces, the cell, then `pad - pad // 2` spaces (when `pad` is odd the extra space goes on the right).
   - The original cell string, including its ANSI codes, is kept intact. Only spaces are added outside it.
8. **Build lines.**
   - Join the padded cells of a row with `sep`, then apply `.rstrip()` to the whole line. This removes all trailing whitespace, including the padding of the last column and any trailing whitespace at the end of the last cell. A line that becomes empty is still emitted as an empty line (rows are never skipped).
   - The header line, if present, uses the same alignment and padding as data rows.
   - When headers are present, the header line is followed by a rule line: for each column, `"-"` repeated by the column width, joined with `sep`, then `.rstrip()`. The rule is not aligned or padded. A column of width 0 contributes an empty string, with no minimum width.
   - Data rows follow in input order, never sorted or de-duplicated.
9. **Write the output.** Emit each line with one `echo(line, file=file, err=err, color=color)` call per line, with default `nl=True`. Build all lines before writing the first, so a failure cannot leave partial output.

`sep` can be any string, including `""`, with no validation.

Semantics of `file`, `err` and `color` are exactly those of `echo`: `err=True` sends everything to stderr, `file=` sends it to the given stream. With `color=True` the ANSI codes are kept, with `color=False` they are removed, and with `color=None` the normal `echo` auto-detection applies (under `CliRunner` the codes are stripped).

### Edge cases

- Empty `rows` and no headers: nothing is printed. Empty `rows` with headers: the header line and the rule line are printed.
- `headers` shorter than the widest row: missing header cells are empty, and the rule covers all columns.
- `headers` longer than every row: rows are padded with empty cells, and the table has `len(headers)` columns.
- `align` shorter than the column count: the remaining columns are left-aligned.
- Calls are independent, with no state kept between them. No warnings are emitted.
- Cells with newlines or tabs get no special handling.

### Examples

```python
click.echo_table([["a", "bb"], ["ccc", "d"]])
# a    bb
# ccc  d

click.echo_table([["apple", 3], ["fig", 12]],
                 headers=["Name", "Qty"], align=["left", "right"])
# Name   Qty
# -----  ---
# apple    3
# fig     12

click.echo_table([["a"], ["abcd"]], align=["center"])
# " a"   (one space, then a; the right-hand padding is stripped)
# abcd

click.echo_table([["a", "b", "c"], ["d"]])
# a  b  c
# d

click.echo_table([["a", "b"], ["c", "d"]], sep=" | ")
# a | b
# c | d

click.echo_table([], headers=["A", "BB"])
# A  BB
# -  --

click.echo_table([[click.style("ab", fg="red"), "x"], ["abcd", "y"]], color=True)
# first cell is padded with 2 spaces (not counting the escape codes); codes are kept
```

## Constraints

- Do not modify or delete existing tests. Existing behaviour of `echo`, `style`, `unstyle`, `secho` and everything else in `termui.py` and `click/__init__.py` must remain unchanged. The only code changes are the new function and its export line.
- Keep the change focused: no borders, truncation, wrapping, terminal-width detection, wide-character handling, sorting, dict or object rows, numeric formatting, return value, new exceptions, or Command/Group/Context/help integration.
- Follow the project's style: type annotations, `from __future__ import annotations`, docstrings.
- Docs: add a `## Printing Tables` section to `docs/utils.md`, after the ANSI Colors section and before Pager Support. It should describe `{func}`echo_table``, show a short example with headers and `align`, and carry a `versionadded` 8.6.0 marker.
- Changelog: add a new top section `## Version 8.6.0` to `CHANGES.md` containing the line `Unreleased`, followed by the entry: ``- Add {func}`echo_table` to print rows as an aligned, ANSI-aware table with optional headers and per-column alignment.``
