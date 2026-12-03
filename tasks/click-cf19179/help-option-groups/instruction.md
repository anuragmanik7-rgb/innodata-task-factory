Add `help_section` to options for grouping help output

Long commands tend to accumulate many options, and the single flat `Options:` block in `--help` becomes hard to scan. Authors currently have no way to group related options (for example all networking flags) under their own heading.

Add an optional `help_section` keyword to `click.Option`. Options that share the same section name are listed together under a heading of their own in the help page. This only affects where an option's help row is displayed. Parsing, values, defaults, usage line, completion, error messages and `repr` do not change.

## Requirements

- `Option.__init__` gains `help_section: str | None = None`, placed directly after `deprecated` and before `**attrs`. It is reachable via `@click.option(..., help_section="...")`, via `Option(...)`, and via `Option` subclasses passed as `cls=`. The value is stored unchanged as the `Option.help_section` attribute (no stripping or case-folding).
- `Argument` does not accept the parameter; passing it keeps raising the usual `TypeError` for unknown keywords. No new exports, decorators or flags.
- An empty string raises `ValueError("help_section must not be empty.")` from `Option(...)`, always (not only when asserts are enabled). A whitespace-only name such as `" "` is accepted as is, and its heading is that name followed by a colon (`" :"`), written exactly as the existing section heading logic produces it. Non-string values are not validated.
- Help layout: usage, help text, `Positional arguments` (unchanged), the options sections, then `Commands` for groups (written after all option sections).
- The default section is headed `Options:`. It holds all visible options without a `help_section`, in declaration order, followed by the automatic help option. It is written first.
- Each distinct section name (exact, case-sensitive match) gets one section, headed with the name followed by a colon (e.g. `Network options:`), written after the default section. Names are not translated or altered. Sections are ordered by the first appearance of each name among the visible options in declaration order. Within a section, options keep declaration order, and options with the same name are merged even if other options sit between them. A section named `"Options"` is a separate second `Options:` section and is never merged into the default one.
- Hidden options (those whose `get_help_record(ctx)` returns `None`) are skipped. A section with no visible options is omitted, and a hidden option never influences section ordering.
- The automatic help option is never sectioned and always sits in the default section, after the unsectioned options. If all user options are sectioned, `Options:` still appears with just `--help`. If the help option is disabled (`add_help_option=False` or no help names remain) and all visible options are sectioned, there is no `Options:` section at all, and the only headings are the named sections. If a user option takes over a help name and has a `help_section`, it is a normal sectioned option and the default help option is dropped as before.
- Rows are the same `(spec, help)` pairs as before, including `[default: ...]`, `[env var: ...]`, `[required]` and `(DEPRECATED)` markers (the existing `get_help_record` output is reused unchanged, so a deprecated option keeps whatever `(DEPRECATED...)` label it has today). Each section is written separately, so column widths and wrapping are computed per section.
- Arguments and non-`Option` parameters are never put in named sections.
- `Option.to_info_dict()` includes `"help_section"` only when the value is not `None`; otherwise the output is exactly as before. Context and group info dicts pick it up through their params.

## Example

```python
@click.command()
@click.option("--name", help="Your name.")
@click.option("--host", help_section="Network options", help="Host.")
@click.option("--port", type=int, help_section="Network options", help="Port.")
def cli(name, host, port): ...
```

`cli --help` prints (exit code 0):

```
Usage: cli [OPTIONS]

Options:
  --name TEXT  Your name.
  --help       Show this message and exit.

Network options:
  --host TEXT     Host.
  --port INTEGER  Port.
```

## Constraints

- Do not modify or delete existing tests. Help output of commands that do not use `help_section` must remain byte-for-byte identical, and no existing signature or message changes besides the new keyword.
- Do not change `HelpFormatter`, and do not add module-level imports of standard-library modules in `core.py`.
- Keep the change focused and in the project's typed style.
- Document the parameter in the `Option` docstring with a `versionadded` note, add a short "Grouping Options into Sections" section with an example to `docs/documentation.md`, and add an entry at the top of `CHANGES.md` under a new unreleased version heading.
