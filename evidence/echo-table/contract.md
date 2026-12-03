# Contract: `click.echo_table`

## 1. Public API

One new public name: the function `echo_table`, defined in `click.termui` and re-exported as `click.echo_table` (`from .termui import echo_table as echo_table` in `src/click/__init__.py`).

```python
def echo_table(
    rows: Iterable[Sequence[Any]],
    headers: Sequence[str] | None = None,
    align: Sequence[str] | None = None,
    sep: str = "  ",
    file: IO | None = None,
    err: bool = False,
    color: bool | None = None,
) -> None
```

The parameter names, order and defaults are exactly as shown. The function returns `None`. Implementers must not add a module-level import of any standard-library module; typing names must come from the existing `t` / `cabc` imports or be quoted annotations (the file already uses `from __future__ import annotations`).

The function prints a table. Each line is written with `click.echo` (a single `echo` call per line, `nl=True`), passing `file=file`, `err=err`, `color=color` through unchanged. Hence `err`, `file` and `color` behave exactly as for `echo`: `err=True` writes to stderr, `file` overrides the destination, `color=False` strips ANSI codes from the output, `color=True` keeps them, and `color=None` auto-detects.

## 2. Behaviour

### Cells and columns
- `rows` is consumed once (it may be a generator). Each row is a sequence; each cell is converted with `str()`. `None` becomes `'None'`, `5` becomes `'5'`, and `''` stays empty.
- Number of columns = the maximum of the longest row's length and `len(headers)` (if headers are given). Rows shorter than this are padded with empty-string cells. Headers shorter than the column count are padded with empty-string header cells. A row longer than `headers` is allowed.
- Column width = the maximum visible width over the header cell and all cell strings of that column. Visible width is the display length with ANSI escape codes ignored, as click's existing visible-length measure of a string (`term_len`) computes it. Width is never less than 0.

### Alignment
- `align` is a sequence of strings, one per column, from `'left'`, `'right'`, `'center'`. The values are case-sensitive: `'Left'` is invalid.
- If `align` is `None` or shorter than the column count, the remaining columns are `'left'`. Extra entries beyond the column count are still validated but otherwise ignored.
- Every entry in `align` is validated before anything is printed. An invalid entry raises `ValueError` with the message `Invalid alignment 'x'.` where `x` is the offending value inserted with `repr`-less quoting exactly as `"Invalid alignment '{value}'."` (so the value `'top'` gives `Invalid alignment 'top'.`). With several invalid entries, the first is reported. The check happens even if `rows` is empty. Nothing is written when it raises.
- Padding is based on visible width, so styled cells are padded by the number of missing visible columns, with the ANSI codes kept in the text (before stripping by `echo`).
  - left: the cell followed by spaces.
  - right: spaces before the cell.
  - center: `total = width - visible_len`; the left padding is `total // 2` and the right padding is `total - total // 2` (the extra space goes on the right when odd).

### Lines
- Data line = the padded cells of all columns joined with `sep`.
- With `headers` not `None`, first a header line (the same alignment and padding rules applied to the header cells) and then a rule line follow: `'-' * width` for each column, joined with `sep`. The rule line is not alignment-padded (it is already full width).
- Trailing whitespace is stripped from every line (header, rule and data lines) by removing trailing spaces. A cell that is itself empty or whitespace-only at the end of a line is removed likewise. If a styled cell ends the line, the stripping applies to the final characters of the string, so a trailing ANSI reset code stops stripping at that point (padding after a styled cell is the thing stripped when the styled cell is not last).
- Note that stripping is plain `rstrip()` of whitespace on the composed line string.

### Examples
`click.echo_table([['a', 'bb'], ['ccc', 'd']])` prints:
```
a    bb
ccc  d
```
`click.echo_table([[1, 22]], headers=['id', 'name'], align=['right'])` prints:
```
id  name
--  ----
 1  22
```
`click.echo_table([['x','y']], headers=['abcd','e'], align=['center','right'], sep=' | ')` prints:
```
abcd | e
---- | -
 x   | y
```
(The first data line is `' x  '` centred in width 4: left pad 1, right pad 2, giving `' x  '`, then ` | y`; so the line is ` x   | y`.)
`click.echo_table([['a'], ['b','c','d']])` prints `a` and `b  c  d` (the first row padded with empty cells, then stripped to `a`).
`click.echo_table([[None, 5]])` prints `None  5`.

### Empty input
- Empty `rows` and `headers=None`: prints nothing.
- Empty `rows` with headers: prints the header line and rule line only.
- `headers=[]` (empty but not `None`) with empty rows prints a header line and a rule line that are both empty, i.e. two empty lines (`"\n\n"`). Treat `headers is not None` as the trigger.
- A single empty row `[[]]` with no headers prints one empty line.

## 3. Errors
- Only `ValueError` for invalid alignment, with the message above. No exit code is involved, since this is a plain function. Inside a command it propagates like any other exception.
- No other validation is performed. Non-sequence rows or a non-string `sep` fail naturally with ordinary Python errors that are not part of the contract.

## 4. Interactions
- Independent of Context, envvars, parameters, help output, shell completion and `to_info_dict`; none of them are touched.
- Works under `CliRunner` (output is captured through `echo`); stdout and stderr are pipes, so ANSI is stripped by default unless `color=True`.
- Messages are not translated.

## 5. Non-goals
- No wrapping or truncation to terminal width, no multi-line cell handling, no wide-character (East Asian) width handling beyond what `term_len` provides, no borders or box drawing, no per-cell styling options, no number formatting, no sorting, no column selection, no dict rows, no return value.

## 6. Backwards compatibility
No existing function, message, repr, help text or `to_info_dict()` output changes. The only additions are the new function and its re-export. Existing tests must pass unchanged.
