# Contract: `Group.fallback_command`

No new module, class or function is added, and nothing new is exported from `src/click/__init__.py`. The new public names are the `Group.__init__` keyword argument `fallback_command` and the attribute `Group.fallback_command`.

## 1. API

```python
class Group(Command):
    fallback_command: str | None   # instance attribute, set in __init__

    def __init__(
        self,
        name: str | None = None,
        commands=None,
        invoke_without_command: bool = False,
        no_args_is_help: bool | None = None,
        subcommand_metavar: str | None = None,
        chain: bool = False,
        result_callback=None,
        fallback_command: str | None = None,   # NEW, placed after result_callback, before **kwargs
        **kwargs,
    ) -> None: ...
```

- `fallback_command` is the *registered name* of a subcommand, meaning the key in `Group.commands` or whatever `get_command(ctx, name)` accepts. It is not a Command object.
- It is stored unchanged as `self.fallback_command`.
- It is reachable through `@click.group(fallback_command="run")`, `Group.group(...)` and `CommandCollection(..., fallback_command=...)`, because all of these forward keyword arguments to `Group.__init__`.
- The attribute may be reassigned after construction (`g.fallback_command = "run"`). It is read at resolution time. The chain check below runs only in `__init__`.
- No other public name is added. `Group.resolve_command(self, ctx, args)` keeps its signature and return type `tuple[str | None, Command | None, list[str]]`.

## 2. Construction rules

1. If `chain=True` and `fallback_command is not None`, `Group.__init__` raises `TypeError("fallback_command cannot be combined with chain=True.")`. This is the exact message. It is raised during construction, so there is no exit code.
2. `no_args_is_help` default: when `no_args_is_help is None` and `fallback_command is not None`, it becomes `False`. Otherwise the existing rule applies (`not invoke_without_command`). An explicit `no_args_is_help=True` is honoured, so `cli` with no args shows help exactly as it does today.
3. `subcommand_metavar` default: when `subcommand_metavar is None`, `chain` is false and `fallback_command is not None`, the metavar is `"[COMMAND] [ARGS]..."`. The command token is optional in that case. Explicit values are untouched. Behaviour without a fallback is unchanged.
4. The name is not validated at construction. `""` and unregistered names are accepted there. Commands may be added later.

## 3. Resolution behaviour

The fallback applies only when `fallback_command is not None` **and** `ctx.resilient_parsing` is `False`. When it applies, `resolve_command` returns `(fallback_name, fallback_cmd, full_args)`.

- `fallback_name` is the `fallback_command` string.
- `fallback_cmd` is `self.get_command(ctx, fallback_command)`.
- `full_args` is the original `args` list. The unknown token is NOT consumed and the list is not modified. A copy (`list(args)`) is acceptable.

`Group.invoke` changes as follows. The existing `if not ctx._protected_args:` block (the `invoke_without_command` and "Missing command." handling) is skipped when `fallback_command is not None`. Control goes to the normal non-chain path with `args == []`. Consequently:

- The group callback runs exactly once, via the normal `super().invoke(ctx)` in the subcommand path.
- `ctx.invoked_subcommand` is the fallback name.
- The fallback is then invoked.
- The result callback, if any, receives the fallback's return value.
- This holds whether `invoke_without_command` is `True` or `False`. With a fallback, the "no subcommand" case never occurs.

Cases (group `cli` with subcommands `run` and `sub1`, `fallback_command="run"`):

| Invocation | Outcome |
|---|---|
| `cli sub1 x` | `sub1` invoked with args `['x']`. Unchanged. |
| `cli unknown a b` | `run` invoked with args `['unknown','a','b']` (the `run` context parses these as its own arguments). |
| `cli` (no args) | group callback runs, then `run` is invoked with args `[]`. Help is not shown. |
| `cli run x` | `run` invoked via normal resolution with `['x']`. The token is consumed. |
| `cli --group-opt v unknown a` | group option parsed by the group, then `run` gets `['unknown','a']`. |
| `cli --help` | group help, handled by the group parser before resolution. |
| `cli unknown --help` | with `allow_interspersed_args=False`, `--help` is not consumed by the group, so `run` receives `['unknown','--help']`. It shows `run`'s help or errors per `run`'s own parsing. |
| `cli --flag` (unknown option) | the group parser raises `NoSuchOption` (exit code 2) before resolution, as today. |
| `cli -- --flag` | the group parser drops `--` and leaves `['--flag']`. `run` receives `['--flag']` instead of a `NoSuchOption` error. |
| `cli --flag` with `context_settings={"ignore_unknown_options": True}` on the group | the unknown option stays in the group's remaining args, so `run` receives `['--flag']`. |
| `cli ""` | `run` receives `['']`. |

Other details:

- Name matching: the first token is first looked up with `get_command`. If that fails and `ctx.token_normalize_func` is set, the normalized token is tried. Only if both fail does the fallback apply. The args passed on are the ORIGINAL tokens, not normalized. The fallback name itself is never normalized.
- The fallback may itself be a `Group`. Resolution then continues inside it with the full args.
- `CommandCollection`: the fallback name is looked up through `get_command`, so commands from sources work.
- Sub-context: it is created by the existing code `cmd.make_context(cmd_name, args, parent=ctx)`, so `info_name == fallback_name`. `command_path` is `"<prog> <fallback_name>"`, and the group's usage pieces are included as usual. `default_map[fallback_name]` and `auto_envvar_prefix` expansion use the fallback name.

## 4. Errors

- The fallback applies but `get_command(ctx, fallback_command)` returns `None`. `resolve_command` raises `UsageError("Default command '<name>' is not registered.", ctx=ctx)`, where `<name>` is `fallback_command` inserted literally with no `repr` quoting. The exception type is `click.UsageError`, not `NoSuchCommand`. In standalone mode the exit code is 2 and stderr contains `Error: Default command 'x' is not registered.` This error is raised only when resolution actually needs the fallback. If the first token matches a real command, there is no error. A group whose fallback is never needed is never checked.
- With `fallback_command` unset, all existing errors (`NoSuchCommand`, `Missing command.`, etc.) are unchanged.
- `chain=True` combined with a fallback: see section 2, rule 1.

## 5. Help and introspection

- `Group.format_commands`: for the row whose command name equals `fallback_command`, the help text becomes `f"{short_help} [default]"`. If the short help is empty, the text is `"[default]"` with no leading space. The short help is computed with the existing `limit` first and the suffix is appended after. Hidden fallback commands are not listed, so there is no suffix. Other rows are unchanged.
- Usage line: uses the optional metavar from section 2, rule 3.
- `Group.to_info_dict(ctx)`: the key `"fallback_command"` (value: the string) is added ONLY when `fallback_command is not None`. For groups without it the dict is exactly as before.

## 6. Non-goals

- No support for `chain=True` (only the constructor error).
- No shell-completion changes. When `ctx.resilient_parsing` is true, resolution ignores the fallback and behaves as before. Completion therefore does not offer the fallback's options or arguments for unknown tokens.
- No new decorator parameters or CLI flags beyond the `fallback_command` keyword that `@group(...)` already forwards through kwargs. No change to `Command`.
- No validation of the name at construction or on attribute assignment. No suggestions or fuzzy matching. No change to `NoSuchCommand`.
- `Context` gets no new attributes.

## 7. Backwards compatibility

For any group with `fallback_command=None`, everything is unchanged: parsing, invocation, `resolve_command` return values and errors, the `no_args_is_help` default, the default `subcommand_metavar`, help output, `to_info_dict()` (no new key), repr, and shell completion. All existing tests must pass unmodified.

## 8. Docs and changelog

- `docs/commands-and-groups.md`: add a subsection "Default Command" under Groups with an example (`tool file.txt` meaning `tool run file.txt`). It should state the unchanged-args rule, the `[default]` help suffix and the chain restriction.
- `CHANGES.md`: add an entry at the top, in a new unreleased version section above 8.5.1, mentioning `Group(fallback_command=...)`.
- Add `.. versionadded::` / `:param fallback_command:` to the `Group` docstring.