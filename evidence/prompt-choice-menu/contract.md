# Contract: `click.prompt_menu` (numbered menu prompt)

## 1. New public names

- `click.termui.prompt_menu`, also re-exported as `click.prompt_menu`. Both names refer to the same function object.

```python
def prompt_menu(
    text: str,
    items: collections.abc.Sequence[str],
    default: str | None = None,
    err: bool = False,
    prompt_suffix: str = ": ",
) -> str
```

- All parameters may be passed positionally in this order or as keywords.
- No other public name is added. `click.prompt_menu` must be listed in the package's public exports (`from click import prompt_menu` works).
- The return value is always one element of `items`, with its original casing.

## 2. Normal behaviour

When called, in this order:

1. Validation. If `items` is empty, raise `ValueError("items must not be empty")`. If `default is not None` and `default` is not equal (exact, case-sensitive `==`) to some element of `items`, raise `ValueError("default must be one of items")`. Validation happens before anything is written or read. If both conditions apply, the empty-items error wins.
2. Menu output. Using `echo` (so ANSI styling is stripped when the stream is not a colour-capable terminal), write these lines to stdout, or to stderr if `err=True`:
   - line 1: `text` exactly as given (even if it is the empty string, in which case an empty line is written);
   - then one line per item, in order: two spaces, the 1-based number, `)`, a space, the item. For example `  1) red`.
3. Prompt. The input is requested through the same mechanism `click.prompt` uses to read a line, so tests can feed it with `CliRunner(input=...)` or by patching `click.termui.visible_prompt_func`. The prompt string is `Choice` + (` [n]` if a default is given) + `prompt_suffix`. `n` is the 1-based number of the first element equal to `default`. With `err=True` the prompt goes to stderr like the menu.
   - No default: `Choice: `
   - Default `"green"` in `["red", "green"]`: `Choice [2]: `
   - `prompt_suffix=" > "` gives `Choice > `.
4. Interpreting each entered line. Leading and trailing whitespace is stripped first. Then:
   - Empty after stripping: if `default` is given, return `default`. Otherwise re-prompt silently, with no error message (same as `click.prompt`).
   - Number: if the text is made only of ASCII digits `0-9` (so `+1`, `-1`, `1.0` and non-ASCII digits are not numbers), it is read as a decimal integer (leading zeros allowed, so `02` means 2). If it is between 1 and `len(items)`, the corresponding item is returned.
   - Name: otherwise the text is compared to every item case-insensitively (full-string match, after stripping the input only, not the item). The first matching item in order is returned, in its original casing.
   - Precedence: an in-range number wins over a name. With items `["2", "1"]`, input `2` returns `"1"` (the second item). A numeric-looking text that is out of range (including `0`) falls through to the name comparison, so with items `["10", "x"]` input `10` returns `"10"`.
   - No match: write `Error: invalid selection` (followed by a newline) via `echo` to stdout, or stderr if `err=True`, then prompt again with the same prompt string. The menu is not reprinted.
5. Return the selected item.

Example: `prompt_menu("Pick", ["red", "green"], default="green")` with input `"\n"` returns `"green"`. Under `CliRunner` the output is `Pick\n  1) red\n  2) green\nChoice [2]: \n`.

Example: input `"GREEN\n"` returns `"green"`. Input `"5\n1\n"` writes `Error: invalid selection` once and returns `"red"`.

## 3. Errors

| Situation | Result |
|---|---|
| empty `items` | `ValueError`, message `items must not be empty` |
| `default` not in `items` | `ValueError`, message `default must be one of items` |
| EOF or `KeyboardInterrupt` while reading | `click.Abort` is raised. Inside a command run through `main()` this prints `Aborted!` to stderr and exits with code 1. |
| invalid entry | not an exception; the line `Error: invalid selection` is written and the prompt repeats |

## 4. Edge cases

- Duplicate items: the first match, by number or by name, is used. A number selects exactly that position, so number 2 returns the second element even if equal to the first.
- A single item is valid. Input `1` or its name returns it.
- `err=True` sends text, item lines, error messages and the prompt to stderr, and nothing to stdout.
- `items` may be any sequence of `str`. Behaviour for non-string items is unspecified.
- The input is not hidden, and there is no confirmation prompt.
- Matching is exact on the whole entry. Abbreviations and prefixes are not matched.
- Casing uses full case-insensitive comparison (`str.casefold` semantics).

## 5. Non-goals

- No integration with `click.option(prompt=...)` and no new option or parameter type.
- No multi-select, paging, arrow-key navigation, colours, search or prefix matching.
- No `show_default`, `type`, `hide_input` or `show_choices` parameters.
- No translation or customisation of the `Choice` label or the error text.

## 6. Backwards compatibility

All existing functions (`prompt`, `confirm`, etc.), help output, reprs and error messages are unchanged. Only the new function and its export are added. Existing tests must still pass.

## 7. Documentation

`docs/prompts.md` gets a short section describing `prompt_menu` with an example. `CHANGES.md` gets an entry for the addition.