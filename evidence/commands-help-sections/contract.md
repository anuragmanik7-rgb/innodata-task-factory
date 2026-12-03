# Contract: command categories in Group help

## 1. New public surface

No new module, class or function is added. Nothing new is exported from `src/click/__init__.py`. The feature is one new keyword argument and one new attribute on `click.Command`.

### 1.1 `click.Command.__init__`

A new keyword parameter `category` is appended **after** `deprecated`, so existing positional order is unchanged:

```python
def __init__(
    self,
    name: str | None,
    context_settings=None,
    callback=None,
    params=None,
    help=None,
    epilog=None,
    short_help=None,
    options_metavar="[OPTIONS]",
    add_help_option=True,
    no_args_is_help=False,
    hidden=False,
    deprecated=False,
    category: str | None = None,
) -> None
```

- Default is `None`, meaning uncategorised.
- Validation runs in `__init__` and is not tied to `__debug__`:
  - If `category is not None and category == ""`, raise `ValueError("category must not be empty.")`. The message is exactly that string, ending in a period.
  - Only the exact empty string is rejected.
    - A whitespace-only string such as `" "` is accepted and used verbatim.
    - Non-`str` values are not validated.
- The value is stored unmodified (no strip, no case change) as the public instance attribute `Command.category: str | None`.

### 1.2 Passing `category` through existing factories

No new decorator parameter is declared.

- `@click.command(category="Admin")` and `@click.group(category="Admin")` work because the decorators already forward `**attrs` to the class constructor.
- `@group.command(category="Admin")` and `@group.group(category="Admin")` work for the same reason.
- `click.Group(...)` and `click.CommandCollection(...)` accept `category=` via their existing `**kwargs`, which reach `Command.__init__`.
- Subclasses that forward `**kwargs` to `Command.__init__` accept it too.
- A `ValueError` for `category=""` therefore surfaces at definition time, when the decorator is applied or the object is constructed. It is not a `UsageError`, has no exit code, and is never shown as a CLI message.

### 1.3 `Command.to_info_dict`

- The returned dict gets a new key `"category"` holding `self.category`, which is `None` by default.
- The key is inserted immediately after `"deprecated"`. Key order is irrelevant to dict equality, but the key is placed there for stability.
- `Group.to_info_dict` includes it through `super()`. Every nested command entry under `"commands"` includes its own `"category"` too.
- No other key changes.

### 1.4 `Group.format_commands(ctx, formatter)` behaviour change

Signature is unchanged. See section 2.

## 2. Observable behaviour

`Group.format_commands` is rewritten as follows:

1. Iterate `self.list_commands(ctx)` in that order. For each name, call `self.get_command(ctx, name)`.
   - Skip it if the result is `None`.
   - Skip it if `cmd.hidden` is true.
   - Otherwise keep `(name, cmd)`.
2. If no commands are kept, write nothing, as today.
3. Compute the width limit **once**, over **all** kept commands from every section:
   `limit = formatter.width - 6 - max(len(name) for name, _ in kept)`.
   - Each row's description is `cmd.get_short_help_str(limit)`.
   - The limit is the same as before the feature, and it does not shrink or grow per section.
4. Partition the kept commands:
   - The uncategorised section holds commands whose `category is None`. It is written **first**, under the existing heading `Commands` (rendered `Commands:`, translated via `_("Commands")` as today). It is omitted when it has no commands.
   - Then one section per distinct category value, ordered by the first appearance of that category among the **kept** (visible) commands in `list_commands` order.
   - Within every section, commands keep `list_commands` order.
5. Each section is written with `with formatter.section(<heading>): formatter.write_dl(rows)`.
   - `write_dl` computes the first-column width of each section independently, so each section aligns its own column.
   - The heading is the category string verbatim, with the colon added by `formatter.section`. So `category="Admin"` gives `Admin:`.
   - Category headings are not passed through gettext.

With no categorised commands, the output is byte-for-byte identical to the previous behaviour.

### Example

```python
@click.group()
def cli(): ...

@cli.command(help="Build it.")
def build(): ...

@cli.command(category="Admin", help="Deploy.")
def deploy(): ...

@cli.command(category="Admin", help="Manage users.")
def users(): ...

@cli.command(category="Security", help="Audit.")
def audit(): ...
```

`cli --help` (default sorted `list_commands`: audit, build, deploy, users) prints:

```
Usage: cli [OPTIONS] COMMAND [ARGS]...

Options:
  --help  Show this message and exit.

Commands:
  build  Build it.

Security:
  audit  Audit.

Admin:
  deploy  Deploy.
  users   Manage users.
```

`Security` precedes `Admin` because `audit` appears before `deploy` in list order. `Admin`'s column is aligned to `deploy`/`users`, independently of the other sections.

## 3. Errors and messages

| Situation | Exception | Message |
|---|---|---|
| `Command(..., category="")` (also via `@command`, `@group`, `Group`, `CommandCollection`) | `ValueError` | `category must not be empty.` |

- There are no usage errors and no new exit codes.
- Help output uses the existing `Commands:` heading and the verbatim category heading.
- The deprecation suffix `(DEPRECATED)` or `(DEPRECATED: reason)` is unchanged.

## 4. Edge cases

- **Hidden commands** are omitted. A category whose commands are all hidden produces no section and no heading.
- **Category order with hidden commands**: ordering considers visible commands only. If the first command of category `A` in list order is hidden but a later one is visible, `A` is placed by the position of its first visible command.
- **All commands categorised**: no `Commands:` section is printed.
- **Case sensitivity**: categories compare by exact string equality. `"admin"` and `"Admin"` are two distinct sections.
- **Special strings**:
  - A category equal to `"Commands"` yields a second `Commands:` heading and is not merged with the uncategorised section.
  - A trailing colon is not stripped (`"Admin:"` renders `Admin::`).
- **Custom `list_commands`** (a Group subclass with its own order): that order is followed for both section order and in-section order.
- **`get_command` returns `None`** for a listed name: skipped, as today.
- **`CommandCollection`**: category is an attribute of each command object, so commands pulled from sources carry their own categories. The collection renders them through the same `format_commands` via `get_command` and `list_commands`; no collection-specific code is needed. A source group's own `category` has no effect on the commands inside it.
- **Nested groups and chain mode**: a `Group` used as a subcommand can itself have `category`, and it is listed in its parent's section like any command. Chain groups behave the same.
- **Changing `cmd.category` after construction** is honoured the next time help is rendered, with no validation.
- **`short_help` / `help` truncation** for every row uses the single global `limit` from section 2 step 3.
- **Deprecated commands** stay in the section of their category and keep the `(DEPRECATED)` text in the description column.
- **`to_info_dict`**: `category` is `None` when unset, and the string otherwise.
- **Envvars, defaults, `required`, `multiple`**: unaffected, because the feature touches only help formatting and introspection.
- **Shell completion**: unchanged (`shell_complete` ignores categories).
- **Usage line, `Options:` section, epilog**: unchanged.

## 5. Non-goals

- No ordering of categories other than first appearance. There is no sort, priority or explicit category list.
- No `Group`-level API to define categories, descriptions for categories, or category objects.
- No type validation or whitespace trimming of category values.
- No change to shell completion, command lookup, invocation, or error suggestions.
- No translation of category headings.
- No merging of a category named `"Commands"` with the default section.
- No change to `Option`, `Argument` or `Parameter`.
- No new exports in `click/__init__.py`.
- Command groups outside `Group.format_commands` (custom `format_commands` overrides) are not modified.

## 6. Backwards compatibility

- When every command has `category=None`, `Group.format_commands` output is identical to the base commit, including truncation width and blank lines.
- All existing positional and keyword arguments of `Command`, `Group` and `CommandCollection` keep their order and meaning. `category` is appended last.
- `Command.to_info_dict` and `Group.to_info_dict` gain only the one `"category"` key. Existing tests that compare full info dicts, such as `tests/test_info_dict.py`, must add `"category": None` to their expected command dicts, and no other change is allowed.
- The `hidden`, `deprecated`, `short_help` and `help` semantics are unchanged.

## 7. Documentation and changelog

- `docs/commands-and-groups.md` gets a short subsection, for example "Grouping Commands in Help" under Groups, with an example using `category=` and a `{versionadded}` marker.
- `CHANGES.md` gets a new top entry (a new unreleased version heading above 8.5.1) such as: "Add a `category` argument to {class}`Command`; {meth}`Group.format_commands` lists categorised subcommands in separate headed sections, and {meth}`Command.to_info_dict` reports `category`."
