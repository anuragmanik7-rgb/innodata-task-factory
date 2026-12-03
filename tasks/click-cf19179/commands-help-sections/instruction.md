Group help: list subcommands in categories

Large CLIs often have many subcommands that belong to different areas (for example everyday commands versus administrative ones). Today `Group` help lists them all under one `Commands:` heading, with no way to separate them. This feature lets a command declare a category, and the parent group's help then shows commands in separate headed sections.

Add an optional `category` argument to `click.Command`. Because `Group` and `CommandCollection` forward keyword arguments to `Command`, and the decorators forward unknown keywords, it works for `@click.command`, `@click.group`, `@group.command` and `@group.group` as well as the classes directly.

Requirements

- `Command.__init__` gets a new keyword parameter `category: str | None = None`, placed last (after `deprecated`). It is stored as a plain public attribute `Command.category`, default `None`. Reassigning it later (`cmd.category = "Admin"`) is honoured by help output and `to_info_dict`. Assignment is not validated.
- `category=""` (exactly the empty string) raises a plain `ValueError` with the message `category must not be empty.` at construction time, independent of `python -O`. Any other string, including whitespace-only, is accepted verbatim, with no trimming or normalisation. `None` means uncategorised.
- `Group.format_commands` (also used by `CommandCollection` and subclasses that do not override it) behaves as follows:
  - Commands are taken in `list_commands` order; commands that resolve to `None` or are hidden are skipped, as before.
  - Uncategorised visible commands are rendered first in a section headed with the usual `Commands:` heading.
  - Then one section per category, in order of first appearance among the visible commands (not alphabetical). The heading is the category string verbatim followed by `:`, untranslated and unaltered. Categories compare exactly (case-sensitive, untrimmed), so `Admin` and `admin` are different sections.
  - A category literally called `Commands` is not merged with the uncategorised section; it produces a second `Commands:` section after it.
  - Commands keep `list_commands` order within a section. A section with no visible commands is not rendered at all; if nothing is visible, nothing is written, as before.
  - Each section is its own `formatter.section` with one `write_dl`, so each section aligns its description column using its own names and sections are separated by a blank line like the existing ones.
  - The short-help width limit is computed once over all visible commands across all sections (`formatter.width - 6 - longest visible name`), the same value as before when no categories are used. Deprecated commands keep their existing suffix and appear in their own category's section.
- For `CommandCollection`, the category used is that of the command object returned by `get_command`, from whichever source. A source group's own category does not affect how its subcommands are listed.
- `Command.to_info_dict` adds a `"category"` key with the string value only when the category is not `None`; otherwise the dict is unchanged. A group's dict embeds its subcommands' dicts, so categorised subcommands show the key there too, and a categorised group shows it in its own dict.
- Nothing else changes: a command's own help page, `repr`, shell completion, chain mode, `invoke_without_command`, error messages and exit codes are unaffected. Subclasses overriding `format_commands` keep their override. Output for code that never passes `category` must be byte-for-byte identical to before.

Example

```python
@click.group()
def cli(): ...

@cli.command()
def init():
    """Create a repo."""

@cli.command(category="Admin")
def purge():
    """Delete data."""

@cli.command(category="Admin")
def audit():
    """Show log."""

@cli.command(category="Extras", hidden=True)
def secret(): ...
```

`cli --help` prints:

```
Usage: cli [OPTIONS] COMMAND [ARGS]...

Options:
  --help  Show this message and exit.

Commands:
  init  Create a repo.

Admin:
  audit  Show log.
  purge  Delete data.
```

`Extras:` is absent because its only command is hidden.

Constraints

- Do not modify or delete existing tests; all existing tests must keep passing.
- Keep the change focused: no new exported names, no ordering options for categories, no group-level default or inheritance, no per-category descriptions, no type validation of `category`.
- Follow the project's typed style.
- Documentation: add a subsection under Groups in `docs/commands-and-groups.md` describing `category=` with a short example; add `:param category:` with `.. versionadded:: 8.6.0` to the `Command` docstring; add a `## Version 8.6.0` (Unreleased) section at the top of `CHANGES.md` noting that `Command` accepts `category`, which makes `Group` help list subcommands in separate headed sections.
