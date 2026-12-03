Add `needs_options` and `conflicts_with_options` to options

Click has no built-in way to say "this option only makes sense together with that one" or "these two options are mutually exclusive". Today users write that check by hand inside the command body or in a callback. This feature lets an option declare, by parameter name, which other options it needs and which it cannot be combined with, and click enforces it during argument parsing with a normal usage error.

The rules apply per command (including groups, subcommands and chained commands), and each command only evaluates the options declared on itself.

## Requirements

- `click.Option` (and therefore `@click.option(...)`) accepts two new keyword arguments, `needs_options: Sequence[str] | None = None` and `conflicts_with_options: Sequence[str] | None = None`. They are stored as new `list[str]` attributes of the same names, in the order given. `None` or an empty sequence gives `[]`. Nothing new is exported from `click/__init__.py`.
- Entries are parameter names (the `Parameter.name` identifier, e.g. `dry_run` for `--dry-run`), not flag spellings.
- Passing a plain `str` for either keyword raises `TypeError` when the option is constructed, with the message `'needs_options' must be a sequence of names, not a string.` or `'conflicts_with_options' must be a sequence of names, not a string.` (matching the keyword used).
- An option counts as "given" when its parameter source is `COMMANDLINE` or `ENVIRONMENT` after all parameters are processed. Only the source matters, not the value: `--no-shout` is given, and an envvar with a falsy value is given. `DEFAULT`, `DEFAULT_MAP` and `PROMPT` never count, for either the owning option or the target.
- After all parameters are processed and before the existing "unexpected extra argument" check, the command walks its options in declaration order (the order in `command.params`). For each given option, first check `needs_options` in list order; the first target that is not given raises `click.UsageError` with `Option '--a' requires '--b'.`. If no need failed, check `conflicts_with_options` in list order; the first target that is given raises `Option '--a' cannot be used together with '--b'.`. The first failure ends the check, so a conflict declared on both options is reported once, with the earlier-declared option as subject. Options that are not given have none of their rules evaluated.
- In messages, an option is shown as a quoted hint in single quotes: its first `opts` entry starting with `--`, otherwise its first `opts` entry, otherwise its `human_readable_name`. For `--shout/--no-shout` this is `'--shout'`. Do not add the ` (env var: ...)` suffix. For a referenced name, use the first option in `command.params` with that name.
- Errors are `click.UsageError` (exit code 2, with usage and the "Try ... --help" line as usual).
- Unknown names: at the start of `Command.parse_args`, before any parsing, every option's two lists are validated (whether or not the option is given), in declaration order, `needs_options` before `conflicts_with_options`. The first unknown name raises a plain `TypeError` (not a ClickException, so it propagates even in standalone mode) with `Option '--a' refers to unknown parameter 'zzz'.`, where `'--a'` is the hint of the option carrying the rule. A valid target is the name of an `Option` in the same command. Names of Arguments, of other commands' parameters, of the automatic help option, or the option's own name are unknown. Validation is not done in `Option.__init__`, help rendering, completion or `to_info_dict`.
- With `resilient_parsing=True` there is neither validation nor enforcement (so shell completion is unaffected).
- Precedence: a `MissingParameter` for `required=True` and eager exits such as `--help` happen during processing and win over rule errors. `multiple=True` and `count=True` options follow the same given rule.
- `Option.to_info_dict()` gains the keys `needs_options` and `conflicts_with_options` (both lists, unused one `[]`) only if at least one list is non-empty; otherwise output is unchanged.

## Examples

```python
@click.command()
@click.option('--user', needs_options=['password'])
@click.option('--password')
def cli(user, password): click.echo(f'{user}/{password}')
```

- `--user bob` exits 2 with `Error: Option '--user' requires '--password'.`
- `--user bob --password x` prints `bob/x`; no arguments prints `None/None`.
- A default on `--password` does not satisfy the need; `PW=x` via `envvar='PW'` does.

```python
@click.option('--json', 'as_json', is_flag=True, conflicts_with_options=['as_csv'])
@click.option('--csv', 'as_csv', is_flag=True)
```

`--json --csv` exits 2 with `Error: Option '--json' cannot be used together with '--csv'.`

## Constraints

- Do not modify or delete existing tests; add tests of your own if you like.
- Without either keyword, behaviour must be unchanged: parsing, messages, help, usage, completion and every `to_info_dict()` output. No new warnings and no new module-level imports.
- No value-dependent rules, no rules on Arguments or groups, no automatic symmetry, no combined error messages, and no evaluation in `Context.invoke` or `forward`.
- Keep the change focused, typed, and in the project's style; add a short docs/changelog note.
