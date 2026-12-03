Add a default (fallback) subcommand to click.Group

When a user types `tool file.txt`, many CLIs want this to mean `tool run file.txt`. Today click's `Group` can only report "No such command 'file.txt'." (or "Missing command." / help when nothing is given). Maintainers have to work around this by overriding `resolve_command` in a subclass. This request adds first-class support: a group can name one of its subcommands as the fallback. If the first positional token does not match any command, the group dispatches to the fallback and passes it all of the original arguments.

## Requirements

### New public API

`click.Group.__init__` gets a new keyword argument `fallback_command: str | None = None`. It goes after `result_callback` and before `**kwargs`. The value is stored unchanged as the instance attribute `Group.fallback_command`.

- The value is the registered name of a subcommand (the key in `Group.commands`, or any name that `get_command(ctx, name)` accepts). It is not a `Command` object.
- It works through `@click.group(fallback_command="run")`, `Group.group(..., fallback_command=...)` and `click.CommandCollection(..., fallback_command=...)`.
- The attribute may be reassigned after construction (`g.fallback_command = "run"`). It is read at resolution time, so reassignment takes effect. The chain check below runs only in `__init__`.
- Nothing new is exported from `click`. `Group.resolve_command(ctx, args)` keeps its signature and return type.

### Construction rules

1. `chain=True` together with a non-None `fallback_command` raises `TypeError("fallback_command cannot be combined with chain=True.")` from `Group.__init__`. `chain=True` alone is unaffected.
2. If `no_args_is_help` is None and `fallback_command` is not None, `no_args_is_help` becomes `False`. Otherwise the existing default applies (`not invoke_without_command`). An explicit `no_args_is_help=True` is honoured, so a bare `cli` still shows help.
3. If `subcommand_metavar` is None, `chain` is false and `fallback_command` is not None, the metavar is `"[COMMAND] [ARGS]..."`. Explicit values are kept as given. Without a fallback the default metavar is unchanged.
4. The name is not validated at construction. `""` and names that are not registered are accepted, and commands may be added later.

### Resolution

The fallback applies only when `fallback_command is not None` and `ctx.resilient_parsing` is false (resilient parsing, used for shell completion, behaves exactly as before and ignores the fallback). When it applies, `resolve_command` returns `(fallback_name, fallback_cmd, full_args)`:

- `fallback_name` is the `fallback_command` string, never normalized.
- `fallback_cmd` is `self.get_command(ctx, fallback_command)`.
- `full_args` equals the original `args` list. The unknown token is not consumed, and the caller's list is not modified (a copy is fine).

Matching: the first token is looked up with `get_command`. If that fails and `ctx.token_normalize_func` is set, the normalized token is tried. Only if both fail is the fallback used. The args passed on are always the original, un-normalized tokens. If the first token matches a real command (directly or via normalization), normal resolution happens and the fallback is not involved.

The fallback may itself be a `Group`, in which case resolution continues inside it with the full args. For `CommandCollection`, the fallback is looked up through `get_command`, so commands from its sources work.

### Invocation

When `fallback_command` is not None, `Group.invoke` skips the "no subcommand" handling (the `invoke_without_command` branch and the "Missing command." error). It proceeds through the normal single-command path with empty remaining args, so:

- The group callback runs exactly once.
- `ctx.invoked_subcommand` is the fallback name.
- The fallback command is then invoked.
- A result callback, if any, receives the fallback's return value.
- All of this holds for `invoke_without_command` True or False.

The sub-context is created the usual way, so its `info_name` is the fallback name, its `command_path` is `"<prog> <fallback_name>"`, and `default_map[<fallback_name>]` and `auto_envvar_prefix` expansion use the fallback name.

Behaviour for a group `cli` with subcommands `run` and `sub1` and `fallback_command="run"`:

| Invocation | Outcome |
|---|---|
| `cli sub1 x` | `sub1` gets `['x']` (unchanged) |
| `cli unknown a b` | `run` gets `['unknown','a','b']` |
| `cli` | group callback runs, then `run` runs with `[]`; no help |
| `cli run x` | `run` gets `['x']` (token consumed) |
| `cli --group-opt v unknown a` | group parses its option; `run` gets `['unknown','a']` |
| `cli --help` | group help |
| `cli unknown --help` with `allow_interspersed_args=False` on the group | `run` gets `['unknown','--help']` (so it shows run's help, usage `cli run`) |
| `cli --flag` | group parser raises `NoSuchOption`, exit code 2, as today |
| `cli -- --flag` | group parser drops `--`; `run` gets `['--flag']` |
| `cli --flag` with `ignore_unknown_options=True` in the group's context settings | `run` gets `['--flag']` |
| `cli ""` | `run` gets `['']` |

### Errors

If the fallback applies but `get_command(ctx, fallback_command)` returns None, `resolve_command` raises `click.UsageError("Default command '<name>' is not registered.", ctx=ctx)`. `<name>` is the fallback string inserted literally, with no repr quoting. It is a plain `UsageError`, not `NoSuchCommand`. In standalone mode the exit code is 2 and the output contains `Error: Default command 'x' is not registered.`. The error is raised only when the fallback is actually needed: if the first token matches a real command, nothing is checked. Without a fallback, all existing errors are unchanged.

### Help and introspection

- `Group.format_commands`: in the listing row whose command name equals `fallback_command`, the help text is `"<short_help> [default]"`. If the short help is empty it is just `"[default]"` with no leading space. Compute the short help with the existing limit first, then append the suffix. Hidden commands are still not listed, so a hidden fallback gets no suffix. Other rows are unchanged.
- The usage line uses the optional metavar described above.
- `Group.to_info_dict(ctx)` includes the key `"fallback_command"` (the string) only when `fallback_command` is not None. Otherwise the dict is exactly as before.

### Examples

```python
@click.group(fallback_command="run")
def cli(): ...

@cli.command(context_settings={"ignore_unknown_options": True})
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def run(args):
    click.echo(list(args))
```

`cli foo bar` prints `['foo', 'bar']`. `cli` alone also runs `run` with no args. `cli --help` lists `run` with a `[default]` suffix.

```python
click.Group("g", chain=True, fallback_command="run")  # TypeError
```

## Constraints

- Do not modify or delete existing tests. Groups with `fallback_command=None` must behave exactly as before (parsing, invocation, `resolve_command`, `no_args_is_help` default, default metavar, help, `to_info_dict`, repr, shell completion).
- No changes to `Command` or `Context`, no new decorator parameters, no chain support, no completion changes, no name validation or fuzzy suggestions.
- Keep the change focused and follow the project style (type annotations, docstrings, `from __future__ import annotations`).
- Docs: add a "Default Command" subsection under Groups in `docs/commands-and-groups.md` with an example (`tool file.txt` meaning `tool run file.txt`) that states the unchanged-args rule, the `[default]` help suffix and the chain restriction. Add an entry at the top of `CHANGES.md` in a new unreleased version section above 8.5.1 mentioning `Group(fallback_command=...)`. Add `.. versionadded::` and a `:param fallback_command:` entry to the `Group` docstring.
- Use only ASCII in any text you add.
