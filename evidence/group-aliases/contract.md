# Contract: command aliases in groups

## 1. New public names

No new top-level names are exported from `click`. All changes are in `click.core` and are reached through `click.Group`.

### `Group.add_command(cmd, name=None, aliases=())`
- `aliases` must be accepted as a keyword argument. Its default means "no aliases".
- `aliases` is `None` or a sequence of `str`. A list, tuple or any other non-string sequence is accepted, and `None` is treated as empty.
- The return value is `None`, as before.
- The primary name is `name or cmd.name`, as before. `TypeError("Command has no name.")` is still raised when it is missing.
- Each alias becomes an additional name that resolves to `cmd` in this group.

### `Group.command(*args, aliases=..., **kwargs)` and `Group.group(*args, aliases=..., **kwargs)`
- Both accept an `aliases` keyword.
- `aliases` is NOT passed to `click.command()` / `click.group()`. It is passed only to `add_command` when the decorated command is registered.
- `aliases` is only usable with the parenthesised form, for example `@cli.command(aliases=["rm"])`.
- The decorator still returns the created `Command` / `Group`.

### `Group.aliases_of(cmd_name: str) -> list[str]`
- Returns a new list of the aliases registered for the primary name `cmd_name`, in the order they were registered.
- Returns `[]` when `cmd_name` has no aliases, is not a registered primary name, or is itself an alias.
- Mutating the returned list does not affect the group.
- Aliases come only from this group's own registry. `CommandCollection.aliases_of` does not consult its `sources`.

## 2. Normal behaviour

Example used below:

```python
@click.group()
@click.pass_context
def cli(ctx):
    click.echo(f"invoked={ctx.invoked_subcommand}")

@cli.command(aliases=["rm", "del"], help="Remove an item.")
def remove():
    click.echo("removed")
```

- `cli remove`, `cli rm` and `cli del` all run the `remove` callback and print `removed`.
- `ctx.invoked_subcommand` is the name the user typed. It is `"rm"` for `cli rm`, and `"remove"` for `cli remove`.
- The sub-context's `info_name`, and therefore `command_path` and usage lines such as `Usage: cli rm [OPTIONS]`, uses the typed name.
- The typed name is also what `default_map` lookup and `auto_envvar_prefix` expansion use, because they derive from `info_name`.
- `cli.list_commands(ctx)` returns `["remove"]` only. Aliases never appear in `list_commands`, and `cli.commands` contains only primary names.
- `cli.get_command(ctx, "rm")` returns the same object as `cli.get_command(ctx, "remove")`.
- `cli.aliases_of("remove") == ["rm", "del"]`.
- A primary-name lookup takes precedence over an alias lookup. This matters if someone mutates `group.commands` directly after registering aliases.
- Re-registering the same primary name replaces the command and also replaces its alias set. The new aliases are exactly the `aliases` given in the new call, and the old aliases stop resolving.
- The same `Command` object may be registered under several primary names. Each registration has its own aliases.
- `add_command` on a group nested in a chain-mode group still raises the existing `RuntimeError` first, before any alias is registered.

### Help listing
In the `Commands:` section, a command that has aliases appears once, as one row. The first column is the primary name followed by ` (` and the aliases joined with `, ` in registration order, followed by `)`:

```
Commands:
  remove (rm, del)  Remove an item.
```

- Aliases do not get their own rows.
- A command without aliases shows its bare name exactly as before.
- A hidden command is not listed, and neither are its aliases.
- The first-column text, including the alias part, is what is used for the column width. The short-help width limit is computed from the longest such text.

### chain=True
Aliases work in chain mode, and each chained token can be a primary name or an alias. For example `cli rm remove` runs `remove` twice. `ctx.invoked_subcommand` stays `"*"` as before.

### token_normalize_func
Resolution first tries the typed token exactly. If nothing matches and a `token_normalize_func` is set, it tries the normalized token against primary names and then aliases. Aliases are matched against the text exactly as registered, with no normalization applied to registered aliases. Example: with `token_normalize_func=str.lower` and alias `"rm"`, typing `RM` resolves.

### NoSuchCommand suggestions
When the typed name is unknown, the error message is unchanged. The "Did you mean" suggestions are computed from primary names only, so aliases are never suggested, neither on their own nor beside their primary name. A group with no aliases behaves exactly as before.

### Introspection (`Group.to_info_dict`)
- When at least one listed command has aliases, the group's info dict gets an additional key `"aliases"`. Its value is a dict that maps each primary name that has aliases to its list of aliases, for example `{"remove": ["rm", "del"]}`. Primary names without aliases are omitted.
- When the group has no aliases, the key `"aliases"` is absent, so the output is identical to today's.
- The `"commands"` mapping contains primary names only.

### Shell completion
Completion of a subcommand name (for the group itself, and for sibling commands in chain mode) offers aliases as well. Candidates are produced per command in `list_commands` order. Each primary name is followed immediately by its aliases in registration order, and each candidate is filtered by `startswith(incomplete)`.
- Each alias item carries the same help text (the command's short help) as its primary item.
- Hidden commands and their aliases are not offered.
- In chain mode, the existing exclusion of tokens already typed in the current invocation applies to the typed token only. Typing an alias does not hide its primary name from completion.
- With no aliases, completion output is unchanged.

## 3. Errors

All registration errors are raised from `add_command` (and therefore from `Group.command` / `Group.group` at decoration time). They are programmer errors, not CLI usage errors, so no exit code or usage message is involved. Validation happens before any state changes, so a failing call leaves the group completely unchanged.

Check order: (a) type of `aliases`, (b) the new primary name against existing aliases, (c) each alias left to right.

| Condition | Exception | Message |
|---|---|---|
| `aliases` is a `str` | `TypeError` | `'aliases' must be a sequence of strings, not a string.` |
| an element is not a `str` | `TypeError` | `Alias must be a string, got int.` (the type's `__name__`) |
| an element is `""` | `ValueError` | `Alias must not be empty.` |
| an alias equals an existing primary name in the group, an alias of another command, the name this command is being registered under, or an earlier alias in the same list | `ValueError` | `Alias 'rm' conflicts with an existing command.` (the offending alias is quoted with `!r`-style single quotes) |
| the primary name being registered is currently an alias of another command | `ValueError` | `Command name 'rm' conflicts with an existing alias.` |

An alias that belongs to the same primary name being re-registered is not a conflict, because the old alias set is dropped. Registering an alias that equals the primary name being re-registered is still a conflict with the new name.

## 4. Edge cases

- `aliases=()`, `[]` or `None`: identical to not passing aliases.
- Aliases are case sensitive: `"RM"` and `"rm"` are distinct aliases.
- The same alias list order determines help and completion order.
- A group created with `commands={...}` or a list has no aliases until `add_command(..., aliases=...)` is used.
- Subclasses of `Group` that override `get_command` or `list_commands` keep their own behaviour. The default `Group.get_command` resolves aliases.
- `CommandCollection`: aliases registered directly on the collection behave as described above. Because lookup delegates to `Group.get_command` on each source, an alias registered on a source also resolves through the collection. Source aliases are not shown in the collection's help or info dict, and `aliases_of` on the collection does not report them.

## 5. Non-goals

- No aliases for options or parameters, and no aliases at the `@click.command()` / `@click.group()` decorator level or on `Command` itself.
- No prefix or abbreviation matching, and no automatic alias generation.
- No `remove_command` or alias removal API, and no "deprecated alias" warnings.
- No new command-line flags.
- No change to how `CommandCollection` lists or displays source aliases.
- Alias strings are not normalized or otherwise validated for content, beyond type and non-empty checks.

## 6. Backwards compatibility

- For code that never passes `aliases`, nothing changes: `Group.commands`, `list_commands`, `get_command`, help output, `to_info_dict` (no `"aliases"` key), shell completion, NoSuchCommand messages and `repr` are all identical to today's.
- `add_command(cmd)` and `add_command(cmd, name)` keep their current meaning, including silently replacing an existing primary name.
- `Group.command(...)` and `Group.group(...)` forward every keyword other than `aliases` exactly as before.
- All existing tests must keep passing unchanged.

## Documentation
`docs/commands-and-groups.md` gets a short section on aliases (registration, help listing, `invoked_subcommand`, conflict error). `CHANGES.md` gets an entry for the new `aliases` keyword and `Group.aliases_of`.