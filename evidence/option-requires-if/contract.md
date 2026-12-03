# Contract: `needs_options` / `conflicts_with_options` on `click.Option`

## 1. New public names

No new module, class, function, decorator or command-line flag is added. Nothing is added to `src/click/__init__.py`.

New keyword arguments on `click.core.Option.__init__`, also accepted by `@click.option(...)` because it forwards keyword arguments to `Option`:

```python
Option.__init__(
    self,
    param_decls=None,
    ...,                        # all existing parameters unchanged
    needs_options: Sequence[str] | None = None,
    conflicts_with_options: Sequence[str] | None = None,
    **attrs,
)
```

New instance attributes on `Option`:
- `Option.needs_options: list[str]`
- `Option.conflicts_with_options: list[str]`

- Each attribute is a new `list` holding the given names in the order given. `None` and an empty sequence both give `[]`.
- Each entry is a parameter name, i.e. the Python identifier stored as `Parameter.name`. This is the same name the callback receives. For `--dry-run` it is `dry_run`. It is not a flag spelling.
- Passing a `str` (not a sequence of strings) for either keyword raises `TypeError` at `Option` construction with the message `'needs_options' must be a sequence of names, not a string.` or `'conflicts_with_options' must be a sequence of names, not a string.`, matching the keyword used.
- Elements are assumed to be `str`. Other element types are unspecified.

## 2. Normal behaviour

The rules are checked in `Command.parse_args`, so they apply to `Command`, `Group`, and every subcommand and chained command independently. Each command only evaluates the options declared on that command.

### Terms
- **Given**: an option counts as given when `ctx.get_parameter_source(option.name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT` once all parameters have been processed.
  - Only the source counts, never the value. `--no-shout` of a `--shout/--no-shout` pair is given. An envvar that reads as a falsy flag value is still ENVIRONMENT, so it is given.
  - Sources `DEFAULT`, `DEFAULT_MAP` and `PROMPT` never count as given. Values supplied by a prompt do not satisfy a requirement and do not trigger rules.
- **Declaration order**: the order of options in `command.params` (top to bottom in source for decorators). The automatic help option is never involved.
- **Hint** of an option: its first entry in `opts` that starts with `--`. If none starts with `--`, its first entry in `opts`. If `opts` is empty, its `human_readable_name`. It is wrapped in single quotes. Examples: `'--a'`, `'-x'`. For `--shout/--no-shout` the hint is `'--shout'`. The ` (env var: ...)` suffix of `get_error_hint` is never added.
  - For a referenced name, the hint is that of the first option in `command.params` whose `name` equals it.

### Evaluation
After every parameter has been processed (including the existing conversion of `UNSET` to `None` in `ctx.params`) and before the existing "unexpected extra argument" check, the command walks its `Option`s in declaration order. For each option that is given:
1. For each name in its `needs_options`, in list order: if that name's source is not COMMANDLINE or ENVIRONMENT, raise a `UsageError` with message `Option '--a' requires '--b'.` The first missing requirement is the only one reported.
2. If no requirement failed, for each name in its `conflicts_with_options`, in list order: if that name's source is COMMANDLINE or ENVIRONMENT, raise a `UsageError` with message `Option '--a' cannot be used together with '--b'.` The first conflict is the only one reported.

The first failure ends the check. Because of this, a conflict declared on both options is reported exactly once, using the option that is earlier in declaration order as the subject.

The raised exception is exactly `click.UsageError`. It carries the context (so usage and `Try ... --help` lines are shown), and its exit code is 2. If an option is not given, none of its rules are evaluated. Options that share a `name` (feature-switch groups) are judged by the source of that shared name. Behaviour beyond that is unspecified.

### Examples
```python
@click.command()
@click.option('--user', needs_options=['password'])
@click.option('--password')
def cli(user, password): click.echo(f'{user}/{password}')
```
- `['--user','bob']` -> exit 2, stderr ends with `Error: Option '--user' requires '--password'.`
- `['--user','bob','--password','x']` -> prints `bob/x`, exit 0.
- `[]` -> prints `None/None`, exit 0 (rule not checked).
- `['--password','x']` -> exit 0 (the needing option is not given).
- With `--password` declared with `default='x'`, `['--user','bob']` still fails: a default does not satisfy a need.
- With `envvar='PW'` on `--password` and `PW=x` in the environment, `['--user','bob']` succeeds.
- With `--user` declared with `default='bob'` and no `--password`, the command runs normally: a default does not trigger the rule.

```python
@click.command()
@click.option('--json', 'as_json', is_flag=True, conflicts_with_options=['as_csv'])
@click.option('--csv', 'as_csv', is_flag=True)
def cli(as_json, as_csv): ...
```
- `['--json','--csv']` -> exit 2, `Error: Option '--json' cannot be used together with '--csv'.`
- `['--json']` or `['--csv']` -> runs.
- If both options list each other, `['--csv','--json']` still reports one message only, with `'--json'` as the subject (earlier in declaration order).

## 3. Errors

| Situation | Type | Exit code | Exact message |
|---|---|---|---|
| needed option not given | `click.UsageError` | 2 | `Option '--a' requires '--b'.` |
| conflicting option given | `click.UsageError` | 2 | `Option '--a' cannot be used together with '--b'.` |
| a rule names a parameter that does not exist | `TypeError` | none (not a ClickException, so it propagates even with `standalone_mode=True`) | `Option '--a' refers to unknown parameter 'zzz'.` |
| string passed instead of sequence | `TypeError` | none | see section 1 |

Unknown-name validation:
- It runs at the start of `Command.parse_args`, before any parsing, once per call. It is not done in `Option.__init__`, `get_params`, `to_info_dict`, help rendering or completion.
- It covers both lists of every option in `command.params`, whether or not that option is given. Names are checked in declaration order, `needs_options` before `conflicts_with_options` within an option, and the first unknown name is reported.
- A valid target is the `name` of an `Option` in the same command's `params`. A name that belongs only to an `Argument`, to a parameter of another command, or to the automatic help option is unknown. An option's own name in its own lists is also treated as unknown, with the same message. `'--a'` in the message is the hint of the option that carries the rule.
- Validation is skipped when `ctx.resilient_parsing` is true.

## 4. Edge cases

- `resilient_parsing=True`: no validation and no enforcement. This covers shell completion.
- Empty lists or `None`: no effect.
- Repeated names in a list are harmless. A duplicate failure is reported once because the first failure ends the check.
- `required=True`: a `MissingParameter` raised while processing parameters takes priority over rule errors. Rules run only after all parameters have been processed.
- `--help` and other eager exiting options run during processing, so they win over rule errors.
- `multiple=True` and `count=True` options: given means the source is COMMANDLINE or ENVIRONMENT.
- `envvar`/`auto_envvar_prefix`: an ENVIRONMENT source counts as given, for both the owner and the target.
- `default_map`: DEFAULT_MAP never counts.
- Prompts: a PROMPT source never counts.
- Help output: unchanged, with no mention of the rules.
- Shell completion output: unchanged.
- `to_info_dict`:
  - If at least one of the two lists is non-empty, `Option.to_info_dict()` additionally contains the keys `needs_options` and `conflicts_with_options`, each a `list[str]` in the given order (an unused one is `[]`).
  - If both are empty, neither key is present, so the output is identical to today.

## 5. Non-goals

- No value-dependent rules ("needs b only if a equals X").
- No rules between commands, at group level, or on `Argument`s. `Argument` gains no such keywords.
- No "at least one of" or "exactly one of" rules.
- No change to help text, usage lines, repr, completion, or prompting.
- Rules are not evaluated by `Context.invoke` or `Context.forward`.
- No new Context or Parameter API. No new exception classes. No automatic symmetry of conflicts.
- No collection of multiple errors into one message.
- No new exports in `click/__init__.py`.

## 6. Backwards compatibility

For code that does not pass either keyword:
- Parsing, error messages, exit codes, help, usage, repr, shell completion and every `to_info_dict()` output (Option, Command, Context) are byte-for-byte unchanged.
- The existing warning behaviour of `get_params` is unchanged, and no new warning is emitted anywhere.
- No new module-level import is introduced.
- `Option` subclasses and `@click.option(**attrs)` usage keep working.
