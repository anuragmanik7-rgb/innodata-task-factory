# Named help sections for options

## 1. New public API

There is exactly one new public name: the keyword argument `help_section` on `click.Option`. It also exists as an instance attribute. No new module, class, function, decorator, command-line flag or re-export is added.

### `click.core.Option.__init__`

A new parameter `help_section: str | None = None` is added to the signature. It sits directly after `deprecated` and before `**attrs`, so existing positional callers are unaffected. All other parameters keep their names, order and defaults.

- It is reachable through `@click.option(..., help_section="Network options")`, because the decorator forwards keyword arguments to `Option`.
- It is reachable through `Option(..., help_section=...)` and through any `Option` subclass passed as `cls=`.
- It is stored unchanged as the instance attribute `Option.help_section: str | None`. The string is not stripped, case-folded or otherwise normalised.
- `Argument` does not gain the parameter. Passing `help_section=` to an `Argument` keeps raising the same `TypeError` as any other unknown keyword.

### Validation

If `help_section` is the empty string `""`, `Option(...)` raises `ValueError` with the exact message `help_section must not be empty.`.

- The check is always performed, regardless of `__debug__`.
- A whitespace-only string such as `" "` is accepted as a name. It is not stripped, and its heading is `" :"`.
- No type check is added for non-string values. This is a non-goal.

## 2. Help rendering (`Command.format_options`)

The help page keeps the order: usage, help text, `Positional arguments` (unchanged), options sections, then `Commands` for groups.

The options part is rendered as follows.

1. **Default section.** Heading `Options:`. It contains every visible parameter that is an `Option` with `help_section is None`, plus the automatic help option, in the same order as today. That order is declaration order with the help option last. This section is written first.
2. **Named sections.** Visible options with a non-`None` `help_section` are grouped by exact, case-sensitive string equality of the name. One section is written per distinct name, after the default section.
   - Sections appear in the order in which each name first appears among the visible options in `get_params(ctx)` order, which is declaration order.
   - Within a section, options keep declaration order.
   - Options sharing a name are merged into one section even if other options sit between them in declaration order.
   - Heading text is the name followed by `:` (the same heading style as `Options:`). It is not translated and not altered. For example `Network options` gives `Network options:`.
   - A name equal to `"Options"` gives a second section headed `Options:`, written after the default one. It is never merged into the default section.
3. **Hidden options.** An option for which `get_help_record(ctx)` returns `None` is skipped. This covers `hidden=True` and subclasses that return `None`.
   - A section that has no visible options is omitted entirely.
   - Because only visible options are considered, a hidden option's section name never affects the ordering of the other sections.
4. **Help option.** The automatic help option is never sectioned. It is always listed in the default `Options:` section, after the unsectioned user options.
   - If every user option is sectioned, `Options:` still appears and contains only `--help`.
   - If `add_help_option=False` (or no help names remain) and every visible option is sectioned, no `Options:` section appears.
   - If a user option takes over a help name and has a `help_section`, it is an ordinary sectioned option. In that case the default help option is dropped, as today.
5. **Rows and widths.** Each row is the same `(spec, help)` pair as today, including the `[default: ...]`, `[env var: ...]` and `[required]` suffixes. Each section is written with its own `write_dl` call, so column widths and wrapping are computed per section independently.
6. **Arguments.** They are unaffected. `Argument` rows are never in option sections, and `Positional arguments` is unchanged.
7. **Groups.** `Group.format_options` still writes the commands section after all option sections, including named sections. It needs no behaviour change beyond this.
8. **Other parameters.** A `Parameter` that is not an `Option` is never placed in a named section.

### Example

```python
@click.command()
@click.option("--name", help="Your name.")
@click.option("--host", help_section="Network options", help="Host.")
@click.option("--port", type=int, help_section="Network options", help="Port.")
def cli(name, host, port): ...
```

`cli --help` prints, with exit code 0:

```
Usage: cli [OPTIONS]

Options:
  --name TEXT  Your name.
  --help       Show this message and exit.

Network options:
  --host TEXT     Host.
  --port INTEGER  Port.
```

If all options are sectioned, for example only `--host` with `help_section="Network"`:

```
Usage: cli [OPTIONS]

Options:
  --help  Show this message and exit.

Network:
  --host TEXT  Host.
```

## 3. `to_info_dict`

`Option.to_info_dict()` contains the key `"help_section"` (value: the string) only when `help_section is not None`. When it is `None` the key is absent, so the output for code that does not use the feature is byte-for-byte what it was before. `Context.to_info_dict()` and `Group` output pick the key up through the params. `Parameter.to_info_dict` and `Argument` are unchanged.

## 4. Interaction with other features

The section only affects where the help row is listed.

- **Parsing, values and defaults.** Parsing, values, defaults, `required`, `multiple`, envvars, prompts, callbacks, `deprecated` and parameter sources are unchanged.
- **Usage line.** The usage line is unchanged.
- **Shell completion.** Completion output is unchanged, and completion does not see sections.
- **Error messages.** Error messages are unchanged.
- **Repr.** `repr` is unchanged.
- **Deprecated options.** A deprecated option keeps its `(DEPRECATED)` help label and is listed in its section.
- **`show_default` and `show_envvar`.** These work as today inside sections.
- **Context-level behaviour.** `Context.help_option_names` and `Context.show_default` are unchanged.

## 5. Non-goals

- No section descriptions or section ordering controls.
- No section support for arguments or commands.
- No `help_section` on `Command`, `Group` or `Parameter`.
- No sections inside `Positional arguments`.
- No validation of non-string values.
- No new decorator or command-line flag.
- No translation of section names.
- No change to `HelpFormatter`.

## 6. Backwards compatibility

- Commands that use no `help_section` render help byte-for-byte as before.
- `to_info_dict` output is identical (the key is absent) when the feature is not used.
- No existing public signature changes except the new keyword. No existing message changes.
- No new module-level import of a standard-library module is allowed in `core.py`.

## 7. Documentation and changelog

- `docs/documentation.md` gets a short section, for example "Grouping Options into Sections", with an example.
- `CHANGES.md` gets an entry at the top, under a new unreleased version heading, describing `Option(help_section=...)`.
- The `Option` docstring documents the parameter, including a `versionadded` note.
