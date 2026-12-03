# Command aliases for subcommands in groups

Click groups have exactly one name per subcommand. Many command line tools let users type a short or alternative name (for example `rm` for `remove`) without registering the same command several times by hand. Registering the same object twice makes the help output show duplicate rows and gives no way to tell which names are the same command. This is awkward for CLIs that want short forms or want to keep an old name working after a rename.

I propose an `aliases` keyword on `Group.add_command(cmd, name=None, aliases=())`, `Group.command` and `Group.group`, plus a new `Group.aliases_of(cmd_name)` method. `aliases` is `None` or a sequence of `str`; `add_command` still returns `None` and the primary name is still `name or cmd.name`. On `command`/`group` the keyword is used only when registering the command (not passed to `click.command()`/`click.group()`), works with the parenthesised decorator form, and the decorator still returns the created command. `aliases_of` returns a new list of the aliases of a primary name in registration order, or `[]` if the name has none, is unknown, or is itself an alias. `CommandCollection.aliases_of` does not consult its sources.

```python
@click.group()
@click.pass_context
def cli(ctx):
    click.echo(f"invoked={ctx.invoked_subcommand}")

@cli.command(aliases=["rm", "del"], help="Remove an item.")
def remove():
    click.echo("removed")
```

```
$ cli rm
invoked=rm
removed
$ cli --help
...
Commands:
  remove (rm, del)  Remove an item.
```

## Behaviour

- Resolution: `remove`, `rm` and `del` all run the same command, and `get_command(ctx, "rm")` returns the same object as for `"remove"`. `ctx.invoked_subcommand` and the sub-context `info_name` (hence command path, usage such as `Usage: cli rm [OPTIONS]`, `default_map` and `auto_envvar_prefix`) use the name typed. `list_commands` and `commands` hold primary names only, and a primary name wins over an alias.
- Registration: re-registering a primary name replaces the command and its whole alias set. The same command object may be registered under several names, each with its own aliases. Aliases are case sensitive. `None`, `()` and `[]` equal no aliases. In a chain-mode group the existing `RuntimeError` from `add_command` is raised first.
- Help: a command with aliases is one row; the first column is the primary name, ` (`, the aliases joined by `, `, then `)`. That whole text counts for column width and the short-help limit. Hidden commands and their aliases are not listed. Commands without aliases look as before.
- `chain=True`: each token may be a primary name or an alias (`cli rm remove` runs `remove` twice); `invoked_subcommand` stays `"*"`.
- `token_normalize_func`: the exact token is tried first; then the normalized token against primary names, then against aliases as registered (never normalized). With `str.lower` and alias `"rm"`, `RM` resolves.
- Unknown names: the message is unchanged and "Did you mean" suggestions come from primary names only.
- `to_info_dict`: if any listed command has aliases, the group dict gets an `"aliases"` key mapping each primary name with aliases to its list, e.g. `{"remove": ["rm", "del"]}`; otherwise the key is absent. `"commands"` holds primary names only.
- Shell completion of subcommand names (also siblings in chain mode) also offers aliases: per command in `list_commands` order, the primary name then its aliases in registration order, each filtered by the incomplete text, alias items carrying the primary's help text. Names returned by `list_commands` that `get_command` cannot resolve are skipped, as before. Hidden commands and their aliases are not offered. In chain mode, typing an alias does not hide its primary name.
- `CommandCollection`: aliases registered on the collection work as above. An alias registered on a source also resolves through the collection but is not shown in its help or info dict. Subclasses overriding `get_command` or `list_commands` keep their behaviour.

## Errors

Programmer errors raised from `add_command` (so at decoration time), not usage errors. Validation happens before any change, so a failing call leaves the group unchanged. Checks run in order: type of `aliases`, the new primary name against existing aliases, then each alias left to right.

- `aliases` is a `str`: `TypeError("'aliases' must be a sequence of strings, not a string.")`
- Non-str element: `TypeError("Alias must be a string, got int.")` (the type's name).
- Empty alias: `ValueError("Alias must not be empty.")`
- Alias equal to an existing primary name, another command's alias, the name being registered, or an earlier alias in the same list: `ValueError("Alias 'rm' conflicts with an existing command.")`
- Primary name currently an alias of another command: `ValueError("Command name 'rm' conflicts with an existing alias.")`

An alias belonging to the primary name being re-registered is not a conflict. `TypeError("Command has no name.")` is unchanged.

## Compatibility

Code not using `aliases` behaves exactly as before, including help, completion, `to_info_dict`, errors and `repr`. Existing tests must keep passing. Please also add a short aliases section to `docs/commands-and-groups.md` and a `CHANGES.md` entry.
