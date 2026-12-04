# Contract: option help sections (`help_section`)

## 1. New public surface

No new module, class, function or decorator is added, and nothing new is exported from `click/__init__.py`. The additions are:

- **Keyword argument** `help_section: str | None = None`, accepted as a keyword by `click.core.Option.__init__` and therefore by `@click.option(...)` and `click.Option(...)`. It is documented as `.. versionadded:: 8.5.1`-style text (the version is not tested).
- **Attribute** `Option.help_section: str | None`. It holds the trimmed section title, or `None` when no section was given.
- **Introspection key** `"help_section"` in `Option.to_info_dict()`. It is present only when `help_section` is not `None` (see 4).

`Argument`, `Parameter` and the automatic help option do NOT gain a `help_section` argument. Passing `help_section=` to `click.argument(...)` keeps raising the `TypeError` it raises today for any unknown keyword.

## 2. Normal behaviour

`help_section` is a plain-text heading under which the option is listed in `--help` output.

- An option with `help_section=None` (the default) is listed under `Options:` exactly as today.
- An option with `help_section="Network"` is listed in a separate section whose heading is `Network:`. The heading is written through `formatter.section(title)`, so it renders as the title followed by `:` and the entries are indented as in the existing `Options:` section.
- Ordering of sections in the help page:
  1. The usage line, help text and `Positional arguments` section are unchanged and come first.
  2. The `Options:` section holds every visible option with no section. It includes the automatic help option, which always stays there. It is printed first among the option sections.
  3. Then one section per distinct title, in first-seen order. First-seen order is the order of the command's parameter list as returned by `Command.get_params`, taking only visible (non-hidden) options into account. The title of the first visible option that carries it fixes its position.
  4. For a `Group`, the `Commands:` section is printed after all option sections.
- Inside each section, options keep their parameter-list order.
- Each section is rendered by its own `write_dl` call. The first column width and the wrapping of the description column are therefore computed per section, independently of the other sections.
- If there are no visible unsectioned options (for example `add_help_option=False` and all unsectioned options are hidden), the `Options:` heading is not printed. Sectioned headings are still printed.
- Section titles are compared after trimming, and case-sensitively. `"Network"` and `"network"` are different sections, while `"Network"` and `"  Network "` are the same one.
- The title is used verbatim after trimming. It is not translated, capitalised or altered in any other way.
- A title equal to exactly `"Options"` (after trimming) puts the option into the ordinary `Options:` section. No second `Options:` heading is ever printed. Any other title, including `"Commands"` or `"Positional arguments"`, is printed as its own heading with no special handling.
- Hidden options (`hidden=True`) are omitted as today. A section whose options are all hidden prints no heading and takes no position in the order.
- Deprecated options, options with `show_default`, `show_envvar`, `required`, flags and counts keep their normal help rows. Only the section they sit in changes.

### Example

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

The `Options:`, `Network:` and `Output:` blocks align independently.

## 3. Errors

Validation happens in `Option.__init__`, always (also under `python -O`), before the option is usable.

- `help_section=""` or any whitespace-only string, such as `"   "`, raises `ValueError` with the message `'help_section' must be a non-empty string.`
- A value that is neither `str` nor `None`, such as `5`, `True` or `["a"]`, raises `TypeError` with the message `'help_section' must be a string or None.`

These are programmer errors raised at definition time, not usage errors. They have no exit code and are not caught by Click. No new usage message exists at run time.

## 4. Edge cases and interactions

- Repeating the same title on several options groups them. Different spellings that trim to the same text group too.
- A single option with a section produces a section with one row.
- A command with no sectioned options renders byte-for-byte as before.
- `Option.help_section` stores the trimmed string, for example `"  Network "` becomes `"Network"`. It is `None` when not given.
- `Option.to_info_dict()` gains the key `"help_section"` set to the trimmed title only when `help_section` is not `None`. For every option without a section the dict is exactly what it is today, with no new key. `Command`/`Context` info dicts therefore change only for commands that use the feature.
- Parsing, defaults, `default_map`, environment variables, prompts, callbacks, `ParameterSource`, shell completion and the usage line are unaffected by `help_section`.
- Custom `Command.format_options` overrides are not given special treatment. The feature is implemented in the default rendering.
- Subcommand help pages are rendered independently. Sections are per command and not inherited from a parent group.

## 5. Non-goals

- No section ordering controls, sorting, section descriptions or per-command section configuration.
- No sections for arguments or subcommands, and no `help_section` on the automatic help option or on `help_option`/`version_option` decorators.
- No new exported names, no changes to `HelpFormatter`, and no change to usage-line rendering.
- No translation of section titles.

## 6. Backwards compatibility

For code that never passes `help_section`, all help output, `repr`, `to_info_dict()` output (no `help_section` key), error messages and parameters behave exactly as before. All existing tests must keep passing.