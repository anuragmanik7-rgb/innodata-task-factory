# Add `click.prompt_menu` for numbered menu prompts

## Motivation

Asking the user to pick one value from a short list is common in interactive CLIs. Today `click.prompt` with `type=click.Choice(...)` makes users type the full choice text, and the choices are shown inline in the prompt, which gets unwieldy for longer lists. There is no built-in way to show a numbered menu and accept either the number or the name. Every project ends up hand-rolling this loop, with slightly different handling of defaults, case and invalid input.

## Proposal

Add a new function `click.prompt_menu` (defined in `click.termui`, re-exported from `click`, and included in the package's public exports so `from click import prompt_menu` works):

```python
prompt_menu(text, items, default=None, err=False, prompt_suffix=": ") -> str
```

It prints `text`, then the items as a numbered list, then asks for a choice. The user may answer with an item's number or its name. The return value is always one element of `items`, with its original casing. All parameters can be passed positionally in this order or as keywords. `err=True` sends all output, including the prompt, to stderr.

Example:

```python
color = click.prompt_menu("Pick", ["red", "green"], default="green")
```

Output, with the user just pressing Enter:

```
Pick
  1) red
  2) green
Choice [2]: 
```

`color` is `"green"`. Entering `GREEN` also returns `"green"`. Entering `5` and then `1` prints `Error: invalid selection` once and returns `"red"`.

## Behaviour

- Validation happens before anything is printed or read. Empty `items` raises `ValueError("items must not be empty")`. A `default` that is not exactly equal (case-sensitive) to some item raises `ValueError("default must be one of items")`. If both apply, the empty-items error is raised.
- Output goes through `echo`. The first line is `text` exactly as given (an empty line if `text` is empty). Then one line per item: two spaces, the 1-based number, `)`, a space, the item, e.g. `  1) red`.
- The line is read the same way `click.prompt` reads input, so it can be fed by `CliRunner(input=...)` or by patching `click.termui.visible_prompt_func`. The input is not hidden and there is no confirmation. The prompt string is `Choice`, then ` [n]` if a default is given (`n` is the 1-based number of the first item equal to `default`), then `prompt_suffix`. Examples: `Choice: `, `Choice [2]: `, and with `prompt_suffix=" > "` it is `Choice > `.
- Each entered line is stripped of leading and trailing whitespace, then interpreted:
  - Empty: returns `default` if given; otherwise it re-prompts silently with no error message.
  - Number: text made only of ASCII digits 0-9 is read as a decimal integer (leading zeros are fine, so `02` is 2). `+1`, `-1`, `1.0` and non-ASCII digits are not numbers. If the value is between 1 and `len(items)`, that item is returned. A number selects exactly that position, even when items are duplicated.
  - Name: otherwise the text is compared against each item, full string, using case-insensitive comparison (`str.casefold` semantics). Only the input is stripped, not the items. The first matching item is returned. Abbreviations and prefixes do not match.
  - An in-range number takes precedence over a name: with items `["2", "1"]`, input `2` returns `"1"`. A numeric text that is out of range (including `0`) falls through to name matching, so with `["10", "x"]`, input `10` returns `"10"`.
  - No match: `Error: invalid selection` and a newline are written via `echo` (to stderr if `err=True`), then the same prompt is shown again. The menu is not reprinted.
- EOF or `KeyboardInterrupt` while reading raises `click.Abort`. Inside a command run via `main()` this prints `Aborted!` to stderr and exits with code 1.
- A single item is valid; `1` or its name returns it. With `err=True`, nothing is written to stdout. Behaviour for non-string items is unspecified.
- Non-goals: no integration with `click.option(prompt=...)`, no new parameter type, no multi-select, paging, arrow keys, colours or search, and no `show_default`, `type`, `hide_input` or `show_choices` parameters. The `Choice` label and the error text are not customisable or translated.
- Documentation: add a short section with an example to `docs/prompts.md` and an entry in `CHANGES.md`.

## Compatibility

Code that does not use `prompt_menu` behaves exactly as before; `prompt`, `confirm`, help output, reprs and error messages are unchanged. Existing tests must keep passing.
