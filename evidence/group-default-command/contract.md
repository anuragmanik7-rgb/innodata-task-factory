# Contract: `Group` default subcommand (`fallback_command`)

## 1. New public names

No new module, class, function or decorator is added, and nothing new is exported from `src/click/__init__.py`. The additions are:

| Name | Kind | Signature / type |
|---|---|---|
| `click.Group.__init__` keyword `fallback_command` | keyword argument | `fallback_command: str | None = None`. It sits in the explicit parameter list of `Group.__init__`, after `result_callback` and before `**kwargs`. |
| `Group.fallback_command` | instance attribute | `str | None`. It holds exactly the value passed to the constructor. It may be reassigned later, and the new value is used at the next invocation. |
| `'fallback_command'` key in `Group.to_info_dict()` | dict key | `str | None` |

- `@click.group(fallback_command="run")` and `@parent.group(fallback_command="run")` work with no change to `decorators.py`, because the decorator forwards `**attrs` to the class.
- `CommandCollection` and any `Group` subclass accept the keyword for the same reason (`**kwargs` is forwarded).
- The docstring of `Group` gets a `:param fallback_command:` entry and a `.. versionchanged:: 8.6.0` note.

## 2. Behaviour

In this section "the group" is a non-chain `Group` with `fallback_command="run"`. The fallback is looked up with `self.get_command(ctx, name)`, so `CommandCollection` sources and subclass overrides of `get_command` are honoured. The lookup is exact and case-sensitive.

The group's own options and arguments are parsed first, exactly as today. `Group.allow_interspersed_args` stays `False`, so parsing of the group stops at the first non-option token. Let `rest` be what remains.

1. **Known subcommand.** `cli sub1 x` invokes `sub1` with `['x']`, exactly as before. A real subcommand always wins, even if the fallback has the same name as another token.
2. **Unknown first token.** `cli unknown a b` invokes the fallback command `run` with args `['unknown', 'a', 'b']`. The unknown token is NOT consumed, and the list is passed unchanged. The group callback runs first, once. `ctx.invoked_subcommand` is `"run"`.
3. **No arguments.** `cli` (empty `rest`) invokes the fallback with args `[]`. This replaces both "Missing command." and the automatic help.
   - Without an explicit `no_args_is_help`, `Group.__init__` sets `no_args_is_help = False` when `fallback_command` is not `None`. The normal default stays `not invoke_without_command`.
   - If the caller explicitly passes `no_args_is_help=True`, that wins. `cli` with no arguments then behaves exactly as today (`NoArgsIsHelpError`, help shown).
4. **`invoke_without_command=True` and no args.** The group callback runs once, then the fallback runs. `ctx.invoked_subcommand` is `"run"` (not `None`). The result callback receives the fallback's return value, not the group callback's. For a group with a fallback, `invoke_without_command` therefore only matters for `subcommand_metavar` (see below).
5. **Option-looking tokens.**
   - An option that the group does not know, such as `cli --flag`, still raises `NoSuchOption` ("No such option: --flag", exit code 2) during group parsing, exactly as today. The fallback never sees it.
   - After `--` the token reaches `rest`. `cli -- --weird` therefore invokes `run` with `['--weird']`.
   - A lone `-` also reaches `rest` and goes to the fallback.
   - Inside `resolve_command`, an option-looking token that is not a command goes straight to the fallback. The existing "re-parse so `--help` is handled" step is skipped when a fallback is configured and resolvable.
6. **`--help`.**
   - `cli --help` is consumed by the group and shows the group help, unchanged.
   - `cli unknown --help` hands `--help` to the fallback, because the group stops parsing at `unknown`. It shows the fallback's help, with `command_path` `cli run`.
7. **Fallback context.**
   - The fallback context is created with `cmd.make_context("run", args, parent=ctx)`.
   - `sub_ctx.info_name == "run"` (the configured name, not the unknown token).
   - `sub_ctx.command_path == "cli run"` (group path plus fallback name).
   - `auto_envvar_prefix` (for example `PFX_RUN_...`) and `default_map["run"]` apply to the fallback as they would for an explicit `cli run`.
8. **Fallback that is itself a group.** The args are handed to it as for any subcommand. Its own `NoSuchCommand` or fallback logic applies.
9. **Fallback not registered.** If `fallback_command` is set but `get_command` returns `None`, and the fallback would be needed (unknown first token or empty args), `resolve_command` raises `click.UsageError("Default command 'x' is not registered.", ctx=ctx)`. The message is `f"Default command {name!r} is not registered."`.
   - The exit code is 2.
   - It is raised at resolution time, never at construction. The error is raised before the group callback runs.
   - Example (group `cli` with no params, `fallback_command="x"`, invoked as `cli`):
     ```
     Usage: cli [OPTIONS] [COMMAND] [ARGS]...
     Try 'cli --help' for help.

     Error: Default command 'x' is not registered.
     ```
   - If the first token IS a registered command, no error occurs even when the fallback is missing.
10. **`resolve_command` return value.** For a fallback resolution it returns `(self.fallback_command, fallback_cmd, list(args))` with the full original list. `token_normalize_func` is applied only to the lookup of the user's token, never to `fallback_command`.
11. **Resilient parsing** (`ctx.resilient_parsing`, as used in shell completion).
    - The fallback is used the same way if it resolves.
    - If it does not resolve, no exception is raised. `resolve_command` returns `(None, None, args[1:])` (an empty list if `args` is empty), as today.
    - `args` may be empty, so `resolve_command` must not index `args[0]` blindly when a fallback is configured.

### Chain mode

`Group(chain=True, fallback_command=<any str>)`, including `@click.group(chain=True, fallback_command="x")`, raises `TypeError("fallback_command cannot be combined with chain=True.")` from `__init__`.

- The check runs whenever `fallback_command is not None`.
- It runs before the existing `RuntimeError` about optional arguments in chain mode.
- Chain behaviour is otherwise untouched. Setting `.chain = True` or `.fallback_command` after construction is not re-validated.

### Usage line

If `subcommand_metavar` is not given and `fallback_command is not None` (and not chain), the default metavar is the optional form `"[COMMAND] [ARGS]..."`, the same as for `invoke_without_command=True`. An explicit `subcommand_metavar` is respected.

### Help listing

In `Group.format_commands`, the row of the visible command whose listed name equals `self.fallback_command` gets the suffix `" [default]"` appended to its short-help text.

- The suffix is appended after the short help is computed (and truncated), so it is never truncated.
- If the short help is empty, the help column is just `"[default]"`.
- A deprecated command shows `"text (DEPRECATED) [default]"`.
- A hidden fallback command is not listed, and nothing changes for it.
- If the fallback name is not registered, nothing is added.
- Example:
  ```
  Commands:
    run   Run a file. [default]
    stop  Stop it.
  ```

### `to_info_dict`

`Group.to_info_dict(ctx)` always contains the key `"fallback_command"`. Its value is the configured string, or `None`. The existing keys (including `commands` and `chain`) are unchanged.

## 3. Messages and exceptions

| Situation | Exception | Exact text | Exit code |
|---|---|---|---|
| Fallback names an unregistered command | `click.UsageError` | `Default command 'x' is not registered.` | 2 |
| `chain=True` with `fallback_command` | `TypeError` | `fallback_command cannot be combined with chain=True.` | not applicable (raised at construction) |
| Unknown group-level option | `click.NoSuchOption` (existing) | `No such option: --flag` | 2 |

The fallback command's own errors (extra arguments, missing arguments) are reported by click as usual.

## 4. Edge cases

- `fallback_command=""` (empty string) is not `None`, so the feature is active. It resolves to a command named `""` and normally raises "Default command '' is not registered.". No special-casing.
- `fallback_command=None` (the default) means the feature is off.
- The fallback command is also reachable explicitly (`cli run f.txt`). Explicit and implicit invocation give the same result.
- Repeating or reordering: there is exactly one fallback. It is resolved once per invocation.
- `required`, `envvar` and `default` of the group's own parameters are processed as before, before the fallback is chosen.
- Shell completion: `Group.shell_complete` is unchanged and does not treat the fallback specially. Completion of arguments after an unknown token goes through `resolve_command` and so completes the fallback's parameters.

## 5. Non-goals

- No support for `chain=True`.
- No multiple or ordered fallbacks.
- No fuzzy or prefix matching and no "did you mean" changes.
- No new decorator (such as `@group.default_command`).
- No validation at construction time that the fallback is registered.
- No environment-variable or `default_map` way to set the fallback.
- No changes to `Group.get_command` or `list_commands`, to the `Command` class, to `Context` or `decorators.py`, or to completion listing.
- No new `Context` attributes.

## 6. Backwards compatibility

When `fallback_command` is `None` (the default), behaviour is byte-for-byte unchanged:

- `NoSuchCommand` for unknown commands.
- "Missing command." for no args without `invoke_without_command`.
- The `no_args_is_help` default.
- The `subcommand_metavar` default.
- The help output.
- The `to_info_dict` output, apart from the one new key.
- The signatures of `resolve_command` and `invoke`.

Existing positional and keyword arguments of `Group.__init__` keep their order and meaning.

## 7. Documentation and changelog

- `docs/commands-and-groups.md`: add a "Default Command" subsection under "Groups", after "Group Invocation Without Command". It shows `tool file.txt` meaning `tool run file.txt`, notes that chain mode is unsupported, and notes that `--help` before the token shows the group help.
- `CHANGES.md`: add a new top section `## Version 8.6.0` marked `Unreleased`, with one bullet for the new `Group` `fallback_command` parameter.