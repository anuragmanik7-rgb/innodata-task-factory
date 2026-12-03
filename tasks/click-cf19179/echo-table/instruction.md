Add `click.echo_table` to print simple aligned text tables

Click has helpers for prompting, paging and progress bars, but nothing for the common case of printing rows of data as aligned columns. Command line tools end up hand-rolling column width calculations, which gets awkward once cells contain styled text (ANSI codes) because `len()` over-counts them.

Add a function `click.echo_table` that takes rows of cells, optional headers, and optional per-column alignment, and prints a plain-text table using `click.echo`. It should be defined in `click.termui` and re-exported from `click`.

## Requirements

- Signature: `echo_table(rows, headers=None, align=None, sep="  ", file=None, err=False, color=None) -> None`. Parameter names, order and defaults are exactly these. `rows` is an iterable of sequences (it may be a generator and is consumed once); `headers` is a sequence of strings or `None`; `align` is a sequence of strings or `None`. The function returns `None`.
- Output goes through `click.echo`, one call per line, with `file`, `err` and `color` passed through unchanged. So `err=True` writes to stderr, `file` overrides the destination, `color=False` strips ANSI codes, `color=True` keeps them, and `None` auto-detects.
- Cells are converted with `str()` (`None` becomes `"None"`, `5` becomes `"5"`). The number of columns is the larger of the longest row and `len(headers)`. Short rows and short headers are padded with empty cells. Rows may be longer than `headers`.
- Each column is as wide as its widest cell, including the header cell, measured in visible width (ANSI escape codes ignored, as click's existing `term_len` does). Cells are padded to the column width based on visible width, and the ANSI codes stay in the text.
- Alignment values are `"left"`, `"right"` and `"center"`, case-sensitive. Missing entries (when `align` is `None` or shorter than the column count) default to `"left"`. For `"center"`, when the padding is odd the extra space goes on the right.
- Every entry of `align`, including extras beyond the column count, is validated before anything is printed, even when `rows` is empty. An invalid entry raises `ValueError("Invalid alignment 'top'.")`, where `top` is the offending value; if several are invalid, the first is reported. Nothing is written in that case. No other validation is done.
- Lines are the padded cells joined with `sep`. When `headers` is not `None`, a header line (same alignment rules) is printed first, followed by a rule line of `-` repeated to each column's width, joined with `sep`. The rule line is not otherwise padded. Every line (header, rule, data) has trailing whitespace removed with a plain `rstrip()` of the composed line.
- Empty input: no rows and `headers=None` prints nothing. No rows with headers prints just the header and rule lines. `headers=[]` with no rows prints two empty lines (the trigger is `headers is not None`). A single empty row `[[]]` with no headers prints one empty line.

## Examples

```python
click.echo_table([["a", "bb"], ["ccc", "d"]])
```
```
a    bb
ccc  d
```

```python
click.echo_table([[1, 22]], headers=["id", "name"], align=["right"])
```
```
id  name
--  ----
 1  22
```

```python
click.echo_table([["x", "y"]], headers=["abcd", "e"],
                 align=["center", "right"], sep=" | ")
```
```
abcd | e
---- | -
 x   | y
```

## Constraints

- Do not modify or delete existing tests; existing behaviour, messages and help output must stay unchanged.
- The only public addition is `echo_table` and its re-export in `click/__init__.py`. Do not add new module-level standard library imports to `termui.py`; use the existing `t` / `cabc` imports or quoted annotations.
- No wrapping, truncation, borders, multi-line cells, per-cell styling or return value.
- Keep the change focused and follow the project's typed style. Add a short docstring, and a changelog entry if the project's convention calls for one.
