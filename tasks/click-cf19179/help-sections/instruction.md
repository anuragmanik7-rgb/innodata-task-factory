# Group options under custom headings in `--help` with `help_section`

## Motivation

Commands with many options end up with one long flat `Options:` list in `--help`. Authors cannot group related options (for example network settings versus output settings), so users have to scan the whole list to find what they need. Click only splits subcommands and arguments, not options, so authors resort to stuffing group names into help strings.

## Proposal

Add an optional keyword argument `help_section` (a `str` or `None`, default `None`) to `click.Option`, and therefore to `@click.option(...)`. It is a plain-text heading under which the option is listed in `--help`. Options sharing a heading are listed together in a block titled with that heading followed by a colon. The option stores the trimmed title in a new attribute `Option.help_section` (`None` when not given). `Option.to_info_dict()` gains a `"help_section"` key, present only when a section was given.

`click.argument(...)` and the automatic help option do not get this parameter; passing `help_section=` to `click.argument` keeps raising the usual `TypeError` for unknown keywords.

## Example

```python
@click.command()
@click.option("--name", help="Your name.")
@click.option("--host", help="Host name.", help_section="Network")
@click.option("--port", type=int, help="Port.", help_section="Network")
@click.option("--out", help="Output file.", help_section="Output")
def cli(**kw): ...
```

`cli --help` (width 80) prints:

```
Usage: cli [OPTIONS]

Options:
  --name TEXT  Your name.
  --help       Show this message and exit.

Network:
  --host TEXT     Host name.
  --port INTEGER  Port.

Output:
  --out TEXT  Output file.
```

Each block aligns its columns and wraps its descriptions independently of the others.

## Behaviour

- Options without a section stay under `Options:`, including the automatic help option. This block comes first among the option blocks, after the usage line, help text and positional arguments section.
- Sectioned blocks follow, one per distinct title, ordered by where each title first shows up in the help listing of visible options as they would appear in the flat list today. Within a block, options appear in the same relative order as they would in the flat list. For a `Group`, the `Commands:` section comes after all option blocks.
- Titles are trimmed and compared case-sensitively: `"Network"` and `"  Network "` are the same section, while `"Network"` and `"network"` are different. The title is otherwise used verbatim.
- A title that is exactly `"Options"` after trimming places the option in the ordinary `Options:` block; a second `Options:` heading is never printed. Any other title, even `"Commands"` or `"Positional arguments"`, is printed as its own heading without special handling.
- Hidden options are omitted as before. A section whose options are all hidden prints no heading and takes no position in the order. If there are no visible unsectioned options (for example `add_help_option=False`), the `Options:` heading is not printed, but sectioned headings still are.
- Deprecated options, `show_default`, `show_envvar`, `required`, flags and counts keep their normal rows; only the block changes.
- Invalid values are programmer errors raised when the option is defined, even under `python -O`:
  - An empty or whitespace-only string raises `ValueError("'help_section' must be a non-empty string.")`.
  - Any other non-`str`, non-`None` value (such as `5`, `True` or `["a"]`) raises `TypeError("'help_section' must be a string or None.")`.
- Sections are per command; a subcommand's help page does not inherit its parent's sections. Parsing, defaults, environment variables, prompts, callbacks, shell completion and the usage line are unaffected.

## Compatibility

Code that does not use `help_section` behaves exactly as before: help output is byte-for-byte identical, and `to_info_dict()` has no new key. Existing tests must keep passing.
