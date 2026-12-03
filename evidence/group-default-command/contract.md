# Contract: `Group` `fallback_command`

## 1. New public surface

No new module, class, function or decorator, and nothing new is exported from `src/click/__init__.py`. The only additions are on `click.Group` (`click.core.Group`):

- Keyword argument `fallback_command: str | None = None` on `Group.__init__`. It is placed after `result_callback` and before `**kwargs`. Because it is an explicit parameter of `Group.__init__`, it is **not** forwarded to `Command.__init__`. It is reachable through `@click.group(fallback_command="run")`, `Group(...)`, `CommandCollection(...)` and `Group.group(...)` via the usual kwargs forwarding.
- Instance attribute `Group.fallback_command: str | None`. It holds exactly the value passed, or `None`. It may be reassigned after construction, and the new value is honoured at the next invocation.
- The signatures of `Group.resolve_command(self, ctx, args) -> tuple[str | None, Command | None, list[str]]` and `Group.invoke(self, ctx)` are unchanged. Only their behaviour changes, and only when `fallback_command` is not `None`.

The docstring of `Group` gains a `:param fallback_command:` entry and a `.. versionchanged::` / `versionadded` note.

## 2. Semantics

A group is "in fallback mode" when `fallback_command is not None`. An empty string counts as set, and is handled like any other name that is not registered (see below). A group that is not in fallback mode behaves exactly as before.

A "known command" is a command for which `get_command(ctx, token)` returns non-`None`. If the token is not found and `ctx.token_normalize_func` is set, the normalized token is also tried, exactly as today.

The fallback name is never normalized. It is looked up case-sensitively with `self.get_command(ctx, self.fallback_command)`. This means `CommandCollection` sources and custom `get_command` overrides are honoured.

### 2.1 Non-chain groups

Given the group's own parameters have been parsed and the remaining arguments are `args`:

1. If the first token of `args` is a known command, the existing behaviour applies. The token is consumed and the command receives `args[1:]`. A known command always wins, even when the token equals the fallback name. For example, `cli run x` invokes `run` with `['x']`.
2. Otherwise (the first token is not a known command), the fallback command is invoked with the full original `args` unchanged. The unknown token is NOT consumed.
   - `cli unknown a b` invokes the fallback with `['unknown', 'a', 'b']`.
   - `cli --verbose file.txt`, where `--verbose` is a group option, has the group consume `--verbose`, and the fallback receives `['file.txt']`.
   - `cli unknown --help` passes `--help` to the fallback, which prints the fallback's help.
   - `NoSuchCommand` is never raised for a group in fallback mode when the fallback is registered.
3. If no arguments remain after group parsing (`cli` alone), the fallback is invoked with `[]`. `Missing command.` is not raised.
4. An option-looking first token (one that starts with an option prefix) that reaches `resolve_command` is a token the group's parser left in the rest. This happens with `ignore_unknown_options=True`, or after `--`. In fallback mode it is sent to the fallback, and the existing "re-run `self.parse_args` for option-looking tokens" step is skipped. Without `ignore_unknown_options`, an unknown option before any command (`cli --nope`) still raises the usual `NoSuchOption` (`No such option: --nope`, exit code 2) at group level, as today.
5. `cli --help` and `cli -h`-style help names handled by the group's own help option still print the group's help and exit 0, as today. The fallback is not invoked.
6. `resolve_command(ctx, [])` in fallback mode with a registered fallback returns `(fallback_name, fallback_cmd, [])`. Without fallback mode it behaves as before (it raises `IndexError`).
7. `resolve_command` in fallback mode returns the 3-tuple `(self.fallback_command, cmd, args)`. The third element is a list equal to the original `args`, not `args[1:]`.

When the fallback is invoked:

- The sub-context is created exactly like a normal subcommand: `cmd.make_context(fallback_name, args, parent=ctx)`.
- `sub_ctx.info_name == fallback_name`, so `sub_ctx.command_path` is e.g. `"cli run"`. Auto envvar prefixes and `default_map` lookups use the fallback name, e.g. `CLI_RUN_X`.
- `ctx.invoked_subcommand == fallback_name` while the group callback runs.
- The group callback runs first, then the fallback. The group's result callback (if any) receives the fallback's return value.
- Any error the fallback raises (for example `Got unexpected extra argument (bogus)`) is reported in the fallback's own context, with usage `Usage: cli run [OPTIONS] ...`.

### 2.2 `invoke_without_command` and `no_args_is_help`

- `no_args_is_help` default: when the argument is not passed (`None`) and `fallback_command is not None`, the default is `False` (instead of `not invoke_without_command`). If the caller passes `no_args_is_help=True` explicitly, an empty invocation still shows the group help via `NoArgsIsHelpError`, as today.
- With `invoke_without_command=True` and no remaining arguments in fallback mode, the group callback runs exactly once, then the fallback is invoked with `[]`. `ctx.invoked_subcommand` is the fallback name during the group callback. The result callback is called once with the fallback's return value, not with the group callback's. The group callback does NOT run twice.
- With `invoke_without_command=False` and no remaining arguments, the group callback runs, then the fallback runs (the same flow as an unknown token).
- The fallback is resolved before the group callback runs. If it is not registered, the error is raised first and the group callback does not run.

### 2.3 Missing fallback

If the fallback is needed (rule 2 or 3 above) and `get_command(ctx, fallback_command)` returns `None`, a `click.UsageError` is raised with the message, byte for byte:

`Default command 'x' is not registered.`

Here `x` is `self.fallback_command`, and an empty name yields `Default command '' is not registered.` The error carries the group's context, so standalone output is the usual usage block followed by `Error: Default command 'x' is not registered.` and the exit code is 2. It is raised only when the fallback is actually needed. A group whose fallback is missing but which is invoked with a known command works normally. No error is raised at construction time or at `add_command` time.

### 2.4 Chain mode

`Group(..., chain=True, fallback_command=<any non-None str>)` raises `TypeError("fallback_command cannot be combined with chain=True.")` from `__init__`. The check happens at construction only. `fallback_command=None` with `chain=True` is fine. Assigning the attribute later is not validated.

### 2.5 Help output

In the `Commands:` section, the fallback's row (a non-hidden command whose listed name equals `fallback_command`) has its help column set to the command's short help (including any deprecated label), followed by a single space and `[default]`. If the short help is empty, the help column is exactly `[default]`.

Examples:
- A fallback command with help `Run it.` shows `run  Run it. [default]`.
- A fallback command without help shows `run  [default]`.

The suffix is appended after the short help has been truncated to the normal limit, and the limit computation is unchanged. A hidden fallback command, or an unregistered one, gets no row and no suffix. The usage line, `subcommand_metavar` defaults, and all other help text are unchanged.

### 2.6 Introspection

`Group.to_info_dict(ctx)` gains the key `"fallback_command"` (value: the string) **only when** `fallback_command is not None`. For groups without a fallback the dict is identical to today's. `Command`, `Context` and `Parameter` info dicts are unchanged.

### 2.7 Shell completion

When `ctx.resilient_parsing` is true (which includes shell completion), `resolve_command` ignores the fallback and behaves exactly as before, i.e. it returns `(None, None, args[1:])` for an unknown token. Completion output is unchanged by this feature. It does not complete the fallback's options and it does not mark the default in completions.

## 3. Edge cases (summary)

- Repeated use or ordering: only a single fallback is supported, and group options must precede the first non-option token as with any group (`allow_interspersed_args=False`).
- The fallback may itself be a `Group`. It then parses the full args as its own arguments.
- Case sensitivity: the token match and the fallback name match are case-sensitive, except for whatever `token_normalize_func` does to the token.
- The fallback may be hidden. It still works, but gets no help row.
- Envvars and defaults of the group's own parameters are unaffected.

## 4. Non-goals

- No change to `chain=True` behaviour apart from the `TypeError`.
- No new decorator and no new CLI flag.
- No automatic fuzzy matching or "did you mean" with the fallback. `NoSuchCommand` suggestions are unchanged for groups not in fallback mode.
- No change to `subcommand_metavar` or the usage line.
- No validation of the fallback name at `add_command` time. No completion support.
- No setter that validates the attribute. No new warnings are emitted, since tests run with warnings as errors.

## 5. Backwards compatibility

For every group with `fallback_command=None` (the default), all existing behaviour is identical:

- `resolve_command` results, `NoSuchCommand` handling and `Missing command.`.
- The `no_args_is_help` default.
- Help text and `to_info_dict()` output (no new key).
- Repr, shell completion and the exit codes.

No new module-level imports are permitted in `core.py`.

## 6. Docs and changelog

- `docs/commands-and-groups.md`: add a "Default (Fallback) Command" subsection under Groups. Show a `tool file.txt` -> `tool run file.txt` example, the `[default]` help marker, and the missing-fallback and chain restrictions.
- `CHANGES.md`: add a bullet to the topmost version section. It should mention {class}`Group` `fallback_command`.