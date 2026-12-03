# Contract: command categories in Group help

## 1. New public API

No new top-level names and no new exports. `src/click/__init__.py` does not change.

### 1.1 `click.Command.__init__` (and every subclass that forwards `**kwargs`)

A new keyword parameter is added at the **end** of the signature, after `deprecated`:

```python
category: str | None = None
```

- It is available on `Command`, `Group` and `CommandCollection`, because `Group` forwards `**kwargs` to `Command`.
- It is available through `@click.command(category=...)`, `@click.group(category=...)`, `@group_obj.command(category=...)` and `@group_obj.group(category=...)`. The decorators already forward unknown keyword arguments to the class, so no decorator signature has to change.
- `category` is not a parameter of the `Group` or `CommandCollection` constructors themselves. It is simply forwarded.

### 1.2 Attribute

- `Command.category: str | None` is set in `__init__` to the value passed, and is `None` by default.
- It is a plain public attribute. Reading it at help time gives the current value, so reassigning it after construction (`cmd.category = "Admin"`) is honoured by help output and `to_info_dict`. Assignment is not validated.

### 1.3 Validation

- If `category` is exactly the empty string `""`, `Command.__init__` raises `ValueError("category must not be empty.")`.
  - It is a plain `ValueError`, not a `ClickException`, raised at construction time.
  - The `str()` of the exception is exactly `category must not be empty.`.
  - It is raised regardless of `python -O`.
- Any other string is accepted verbatim. This includes whitespace-only strings, which are not trimmed or normalised.
- Non-string, non-`None` values are unspecified and will not be tested.
- `category=None` means "uncategorised".

## 2. Behaviour of group help

Only `Group.format_commands` changes. It is used by `Group`, `CommandCollection` and subclasses that do not override it.

### 2.1 Collection

1. Iterate `self.list_commands(ctx)` in the order returned.
2. Resolve each name with `self.get_command(ctx, name)`.
3. Skip a command that resolves to `None`, and skip a command with `hidden` true. This is as before.
4. Partition the remaining commands into:
   - the uncategorised commands (`category is None`), and
   - one bucket per distinct category string.
   Category strings are compared exactly, so they are case-sensitive and not trimmed. `"Admin"` and `"admin"` are two different categories.

### 2.2 Rendering

- First, if there are any uncategorised visible commands, render a section headed `Commands:` (the existing translated heading) containing exactly them, in `list_commands` order.
- Then render one section per category, in order of **first appearance** in the `list_commands` order of the visible commands. Each section is headed with the category string followed by `:`, for example `Admin:`.
- Within a section, commands keep their `list_commands` order.
- The heading text is the category verbatim and is not translated, title-cased or otherwise altered.
- A category literally named `Commands` is not merged with the uncategorised section. It yields a second section also headed `Commands:`, rendered after the uncategorised one.
- A section is rendered only if it has at least one visible command. A category whose commands are all hidden produces no heading. If there are no visible commands at all, nothing is written, as before.
- Each section is written as its own `formatter.section(...)` containing one `formatter.write_dl(rows)`. Therefore:
  - each section aligns its own description column, based on that section's own command names, and
  - sections are separated by a blank line exactly like the existing Options and Commands sections.
- Rows are `(command_name, short_help)`, where `short_help = cmd.get_short_help_str(limit)`.
- The `limit` is computed once, from all visible commands across all sections: `limit = formatter.width - 6 - max(len(name) for all visible names)`. With no categories this is the same number as before.
- Deprecated commands keep their `(DEPRECATED)` / `(DEPRECATED: reason)` suffix, unchanged, and appear in the section of their own category.

### 2.3 Example

```python
@click.group()
def cli(): ...

@cli.command()
def init(): """Create a repo."""

@cli.command(category="Admin")
def purge(): """Delete data."""

@cli.command(category="Admin")
def audit(): """Show log."""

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

The names inside `Admin:` are sorted because `list_commands` is sorted by default. `Extras:` is absent because its only command is hidden.

If `list_commands` is overridden to return `["zeta", "alpha"]` and `zeta` has category `"B"` and `alpha` has category `"A"`, the sections come out as `B:` then `A:`, which is order of first appearance and not alphabetical.

### 2.4 `CommandCollection`

The category used is the `category` attribute of the command object returned by `get_command`, whichever source it comes from. A source group's own `category` is irrelevant to how its subcommands are listed. Ordering follows `CommandCollection.list_commands` (sorted union of names). No extra code is required beyond the shared `format_commands`.

### 2.5 `to_info_dict`

- `Command.to_info_dict(ctx)` adds the key `"category"` with the string value **only when `self.category is not None`**. When `category` is `None` the dict has exactly the same keys as before, so the existing info-dict tests are unaffected.
- Because `Group.to_info_dict` embeds each subcommand's dict, a categorised subcommand shows `"category"` inside `info["commands"][name]`, and an uncategorised one does not.
- A categorised `Group` shows `"category"` in its own dict as well.

## 3. Messages, exceptions, exit codes

- The only new message is `ValueError("category must not be empty.")`, raised at construction time as described in 1.3.
- There are no new usage errors and no new exit codes. Invoking commands behaves exactly as before.

## 4. Interactions and edge cases

- **Empty group / all commands hidden:** no command sections are written, as before.
- **Commands whose `get_command` returns `None`:** skipped, as before.
- **Chain mode, `invoke_without_command`, `result_callback`:** unaffected.
- **Environment variables, defaults, `required`, `multiple`:** not touched. Category is not a parameter.
- **Shell completion:** unchanged. Completion items for subcommands neither include nor depend on categories, and ordering is unchanged.
- **Help for a command or group itself:** `category` does not affect that command's own help page. It only affects how its parent lists it.
- **`repr` of a command:** unchanged (`<Command name>`).
- **Same category on a mix of hidden and visible commands:** only the visible ones are listed.
- **Short help and `\f` handling, `short_help`, deprecation text:** unchanged.
- **Subclass that overrides `format_commands`:** its override is used as before. The feature lives only in the base `Group.format_commands`.
- **Group used as a subcommand:** it can be categorised like any command, either through `@group_obj.group(category=...)` or `Group(..., category=...)`.

## 5. Non-goals

- No ordering options for categories (no sorting, no explicit priority list) and no per-category help text or descriptions.
- No `Group`-level default category and no inheritance of a category from the parent group.
- No validation that a category is a `str`, and no trimming or case-folding.
- No categories on options or arguments.
- No change to shell completion, `list_commands`, `get_command`, `add_command`, or the command-name resolution of `Group`.
- No new exported names and no new module-level imports.
- No change to the `Positional arguments` or `Options` sections.

## 6. Backwards compatibility

- For any code that does not pass `category`, help output (including widths and wrapping), `to_info_dict()` (no `category` key), `repr`, completion results and error messages are byte-for-byte identical to before.
- The new `category` parameter is the last one in `Command.__init__`, so existing positional uses are unaffected.
- All existing tests must pass unchanged.

## 7. Documentation and changelog

- `docs/commands-and-groups.md`: add a subsection (under Groups) describing `category=`, with a short example showing the grouped help.
- Add a `.. versionadded:: 8.6.0` note for the `category` parameter in the `Command` docstring (`:param category:`).
- `CHANGES.md`: add a new section at the top, `## Version 8.6.0` with `Unreleased`, and an entry saying that `Command` accepts a `category` argument that makes `Group` help list subcommands in separate headed sections.
