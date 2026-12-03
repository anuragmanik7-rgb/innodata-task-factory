# Contract: Named help sections for options (`help_section`)

## 1. New public surface

The only new public name is a keyword argument. No new module, class, function, decorator, command-line flag or `__init__.py` export is added.

### `click.Option.__init__`

A new explicit keyword parameter `help_section: str | None = None`. Place it in the signature after `show_envvar` and before `deprecated`. It must be a named parameter, not swallowed by `**attrs`, so that it is NOT forwarded to `Parameter.__init__`.

- Stored as the instance attribute `Option.help_section: str | None`.
- `@click.option(..., help_section="Network options")` works with no change to `decorators.py`, because `option()` forwards `**attrs` to `Option`. Subclasses of `Option` that pass kwargs through also work.
- `Argument` does NOT gain `help_section`. Passing it to `click.argument` raises the usual `TypeError` from `Parameter.__init__` for an unexpected keyword.

### Validation (in `Option.__init__`)

- `help_section=""` raises `ValueError("help_section must not be empty.")`.
- The check is exact: `help_section == ""` only. A whitespace-only string such as `" "` is accepted and used verbatim.
- This check applies regardless of `__debug__`.
- A non-str, non-None value (for example `3`) is not validated. No behaviour is specified for it.
- The name is used verbatim, with no stripping and no case folding. `"Network"` and `"network"` are distinct sections.

### `Option.to_info_dict`

The returned dict gains the key `"help_section"` with the attribute value (`None` or a str). All existing keys are unchanged.

## 2. Observable behaviour

`Command.format_options` is changed as follows.

1. Iterate `self.get_params(ctx)` in order. This includes the automatic help option, which is last.
2. Skip `Argument` instances. Arguments are handled only by `format_arguments`, as today.
3. Skip any param whose `get_help_record(ctx)` returns `None` (hidden options).
4. Each remaining option goes into a bucket.
   - The "main" bucket holds options whose `help_section` is `None`. It also holds the help option, which is always in the main bucket.
   - Every other option goes into the bucket for its section name.
5. Sections are keyed by exact string equality.
   - Section buckets are ordered by the first appearance of the name in `get_params` order.
   - Options within a bucket keep `get_params` order.
   - Options with the same name that are not adjacent merge into the one bucket, which sits at the position of the first appearance.
6. Rendering, in this order:
   - If the main bucket is non-empty, render `with formatter.section(_("Options")): formatter.write_dl(main)`.
   - Then, for each named bucket in order, render `with formatter.section(name): formatter.write_dl(rows)`. The heading is the name verbatim; `formatter.section` appends `:`. The name is NOT passed through gettext.
   - Each `write_dl` call computes its own column widths, so widths are independent per section.
7. A named section whose options are all hidden has no bucket and is omitted.
8. The help option has `help_section=None`, so `--help` is always under `Options:`.
   - If every user option is sectioned (or hidden), `Options:` still appears and contains only `--help`.
   - If the command has `add_help_option=False` and no unsectioned visible options, no `Options:` section appears, as today.

`Group.format_options` is unchanged in code. It calls `super().format_options` and then `format_commands`, so `Commands:` comes after all option sections.

### Example

```python
@click.command()
@click.option("--name", help="Your name.")
@click.option("--host", help_section="Network options", help="Host.")
@click.option("--color/--no-color", help_section="Display options")
@click.option("--port", help_section="Network options", help="Port.")
@click.option("--secret", help_section="Hidden stuff", hidden=True)
def cli(**kw): ...
```

Note that decorators are applied bottom-up, but click reverses the collected params, so declaration order is top to bottom as written. `--help` output sections, in order:

1. `Options:` with `--name` and `--help`.
2. `Network options:` with `--host` then `--port`.
3. `Display options:` with `--color / --no-color`.

There is no `Hidden stuff:` section.

## 3. Errors

- `ValueError("help_section must not be empty.")` at `Option` construction. It is raised before the command is used, so it is a plain Python exception, not a UsageError. Exit code and usage handling are not applicable.
- No new runtime or usage messages are added.

## 4. Interactions and edge cases

- Parsing, envvars, defaults, `required`, `multiple`, prompts and shell completion are not affected. Completion lists options regardless of section.
- Usage line, `Positional arguments:` and the epilog are unchanged.
- The `Positional arguments:` section stays before the option sections, as today.
- `show_default`, `show_envvar` and `required` suffixes are rendered in a section's rows exactly as they are in `Options:`.
- Deprecated options keep their label and are sectioned normally.
- The help text of an option with `help_section` set is unaffected.
- An option duplicated across a custom `help_option_names` override behaves as before. Its sectioning follows the rules above.
- Subclasses overriding `get_help_record` returning `None` are treated as hidden.
- Two options sharing a parameter name (feature switches) are bucketed individually by their own `help_section`.
- `Option.get_help_spec` is unchanged.
- `Context.to_info_dict` includes the key through `Option.to_info_dict` only. `Parameter.to_info_dict` (for arguments) is unchanged and has no `help_section` key.

## 5. Non-goals

- No sections for arguments or commands.
- No `help_section` on `Command` or `Group`, no section-level descriptions or ordering controls, no sorting of sections.
- No new formatter API or `HelpFormatter` change.
- No section headings in shell completion.
- No translation of section names.
- No `@click.option_group` decorator.
- No new public export.

## 6. Backwards compatibility

- A command with no `help_section` produces byte-identical help output.
- This includes the case where all options are hidden: no `Options:` section appears, only `--help`'s section if the help option exists.
- `to_info_dict` only gains one key on options.
- Any `Option` subclass constructor that passes `**attrs` through keeps working.
- Existing test suites must keep passing.

## 7. Documentation and changelog

- `docs/documentation.md`: add a short "Grouping Options into Sections" section with an example using `help_section`, next to the other help-page sections.
- `CHANGES.md`: add one bullet under the top (Version 8.5.1) section describing the new `help_section` parameter on {class}`Option`.
- Add a `.. versionchanged::` (or `versionadded`) note and a `:param help_section:` entry in the `Option` docstring.
