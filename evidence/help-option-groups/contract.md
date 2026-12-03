# Contract: named help sections for options (`help_section`)

## 1. New public surface

No new modules, classes, functions or decorators. `src/click/__init__.py` is NOT changed.

### `click.core.Option.__init__` gains one keyword argument

```python
help_section: str | None = None
```

- It is a named keyword parameter of `Option.__init__`, placed after `deprecated` and before `**attrs`. It is passed positionally by nobody; tests use it by keyword.
- `@click.option(..., help_section="Network options")` works unchanged, because the decorator forwards keyword arguments to `Option`. It also works with `click.Option(...)` directly and with `Option` subclasses that pass `**attrs` up.
- Only `Option` gets it. `Argument` and `Parameter` do not. `click.argument(..., help_section=...)` keeps failing with the existing `TypeError` for unknown keywords.

### New instance attribute

`Option.help_section: str | None`. It holds the value passed to the constructor, unmodified (no stripping, no case change). It is `None` by default. It is annotated at class level next to the other `Option` attributes.

### Validation

In `Option.__init__`, `help_section == ""` (the exact empty string) raises:

```
ValueError: help_section must not be empty.
```

The check is unconditional, not guarded by `__debug__`. Any non-empty string is accepted, including whitespace-only strings such as `" "`. Nothing is validated for non-`str` values. That is not part of the contract and is not tested. `None` means "no section".

## 2. Help rendering

`Command.format_options(ctx, formatter)` is changed. `Group.format_options` is not changed: it calls `super().format_options` and then `format_commands`, so commands naturally follow all option sections.

Algorithm, over `self.get_params(ctx)` in order:

1. Skip every parameter that is an `Argument`.
2. For each remaining parameter, call `param.get_help_record(ctx)`. If it returns `None` (hidden options, or any custom parameter returning `None`), skip it.
3. If the parameter is an `Option` whose `help_section` is not `None`, append the record to the bucket for that exact section name. Otherwise append it to the default bucket. Buckets for names are created in order of first appearance in `get_params` order.
4. Render:
   - If the default bucket is non-empty, render `with formatter.section(_("Options")): formatter.write_dl(records)`. This is exactly the existing behaviour.
   - Then for each named bucket, in first-appearance order, render `with formatter.section(name): formatter.write_dl(records)`. The heading is the name followed by `:` (that is how `HelpFormatter.section` works), e.g. `Network options:`. The name is not passed through gettext.

Consequences:

- Options without `help_section` appear under `Options:` exactly as before, so output for code that does not use the feature is byte-for-byte identical.
- The automatic help option has `help_section=None`, so `--help` is always under `Options:`. It comes last in the default bucket, as today, because `get_params` appends it last. If every user option is sectioned, `Options:` is still printed and contains only the help option. If the command has `add_help_option=False` (or all help names are taken) and the default bucket is empty, there is no `Options:` section, as today.
- Within a section, options keep declaration order.
- Sections are ordered by the first appearance of their name in the declaration order of the parameters. A name used by non-adjacent options is merged into a single section placed at its first appearance. It contains all its options in declaration order.
- A section whose options are all hidden is omitted entirely (no heading). A section is never printed empty.
- Names are matched exactly: case-sensitive and whitespace-sensitive. `"net"` and `"Net"` are two sections.
- A section may be named `"Options"`, `"Commands"` or `"Positional arguments"`. It is then rendered as a separate section with that heading, and it is not merged with the built-in one. This is not an error.
- Column widths are computed independently per section, because each section is written by its own `write_dl` call. An option with a long name in one section does not widen the columns of another.
- Section order in a full help page: usage, help text, `Positional arguments` (if any), `Options:`, named sections, `Commands:` (groups only), epilog. Arguments are unaffected by the feature.

### Example

```python
@click.command()
@click.option("--name", help="Your name.")
@click.option("--host", help_section="Network options", help="Host.")
@click.option("--debug", is_flag=True, help_section="Debug options", help="Debug.")
@click.option("--port", help_section="Network options", help="Port.")
def cli(**kw): ...
```

`--help` prints, after the usage line:

```
Options:
  --name TEXT  Your name.
  --help       Show this message and exit.

Network options:
  --host TEXT  Host.
  --port TEXT  Port.

Debug options:
  --debug  Debug.
```

(Column widths and indentation come from the existing formatter; tests should assert on headings, line order and containment rather than on exact padding, except where widths are the point.)

With only sectioned options:

```
Options:
  --help  Show this message and exit.

Network options:
  --host TEXT  Host.
```

## 3. Introspection

`Option.to_info_dict()` adds the key `"help_section"` (value: the section string) ONLY when `self.help_section is not None`. When it is `None` the key is absent, so existing `to_info_dict()` results are unchanged for code that does not use the feature. `Parameter.to_info_dict`, `Argument.to_info_dict`, `Command.to_info_dict` and `Group.to_info_dict` are otherwise unchanged. The key goes in via `info_dict.update(...)` in `Option.to_info_dict`.

## 4. Errors and exit codes

The only new error is the constructor `ValueError("help_section must not be empty.")` above. It is raised at option construction time (decoration/import time), not as a `UsageError`, so there is no usage message and no exit code. No new command-line flags exist. Help output is exit code 0 as before.

## 5. Interactions with existing features (all unchanged)

- Parsing, envvars (`envvar`, `auto_envvar_prefix`, `show_envvar`), defaults, `default_map`, `required`, `multiple`, `count`, flags, prompts, callbacks, `deprecated` and `hidden` behave exactly as without the feature. `help_section` only affects where the help record is listed. The text of each record (default, envvar, required, range, deprecation label) is unchanged.
- Usage line (`[OPTIONS]`, arguments) is unchanged.
- Shell completion is unchanged: sectioned options are completed like any other. Hidden options remain excluded as before.
- `repr` of options and commands is unchanged.
- `get_help_record`, `get_help_spec`, `get_help_extra`, `Command.get_params` keep their signatures and results.
- The help option reuse/override logic in `get_help_option_names` is unchanged. A user option that takes over `--help` and has a `help_section` is listed in its section like any option.
- `CommandCollection` and chained groups render options sections the same way, via the inherited `Group.format_options`.

## 6. Non-goals

- No section descriptions, ordering control, nesting or sorting. No section for arguments or commands.
- No `help_section` on `Command`, `Group`, `Argument` or `Parameter`, and no command-level default section.
- No `help_section` for the automatic help option, and no setting to move it.
- No normalization (strip, case-fold, title-case) of section names, and no translation of them.
- No new `click.*` exports, no new `Context` or `HelpFormatter` settings, no changes to `HelpFormatter`.
- No validation of non-string values.
- Hidden-ness of options is not changed. Hidden options still never appear.

## 7. Backwards compatibility

For any program that does not pass `help_section`, the output of `get_help`, `get_usage`, `to_info_dict`, `repr` and all error messages is identical to before, and all existing tests keep passing. `Command.format_options` must produce exactly the same text in that case.

## 8. Docs and changelog

- `docs/documentation.md`: add a short section (e.g. "Option Sections") after "Documenting Arguments" or "Showing Environment Variables". It explains `help_section`, includes one `click:example` and `click:run` pair, and notes that `--help` stays under `Options:`.
- `CHANGES.md`: add a bullet to the topmost version section stating that `Option` accepts `help_section` to list options under a named heading in the help page, and that `Option.to_info_dict` reports `help_section` when it is set.
- `Option` docstring: add `:param help_section:` and a `versionadded` note matching the version of the top CHANGES section.