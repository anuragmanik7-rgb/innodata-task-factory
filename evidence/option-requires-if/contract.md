# Contract: `needs_options` / `conflicts_with_options` on `click.Option`

## 1. New public names

No new module, class or function is added, and nothing is exported from `src/click/__init__.py`. The change adds two keyword arguments and two attributes to `click.core.Option`.

```python
class Option(Parameter):
    needs_options: list[str]
    conflicts_with_options: list[str]

    def __init__(
        self,
        param_decls=None,
        ...,                       # all existing parameters unchanged, same order
        deprecated: bool | str = False,
        needs_options: cabc.Sequence[str] | None = None,
        conflicts_with_options: cabc.Sequence[str] | None = None,
        **attrs,
    ) -> None: ...
```

- Both new arguments are keyword-style parameters placed after `deprecated` and before `**attrs`. They are also accepted through `@click.option(..., needs_options=[...])`, because the decorator forwards kwargs to `Option`.
- Each argument takes a sequence of parameter **names**. A name is the Python identifier that is the `Parameter.name` of another parameter of the same command, for example `"b"` for `--b` or `"output_file"` for `--output-file`. A bare `str` is NOT accepted.
- `None` becomes `[]`.
- Otherwise the value is stored as `list(value)` in `self.needs_options` and `self.conflicts_with_options`. The stored order is the declared order.
- If either argument is a `str` (or `bytes`), `Option.__init__` raises `TypeError("'needs_options' must be a sequence of parameter names, not a string.")`. For `conflicts_with_options` the message is `"'conflicts_with_options' must be a sequence of parameter names, not a string."`.
- Elements are not validated at construction time, apart from the string check above.
- Duplicates inside one list are kept as given. A duplicate produces no extra effect, because only the first violation is raised.

`Option.to_info_dict()` gains two keys, `"needs_options"` and `"conflicts_with_options"`. Each value is a list copy of the attribute, `[]` when unset. Every other key is unchanged. `Parameter.to_info_dict` and `Argument` are unchanged.

## 2. Behaviour

The rules are checked in `Command.parse_args`, inside the existing method. They run after the loop that calls `handle_parse_result` for every parameter, after the `UNSET` -> `None` conversion, and BEFORE the extra-arguments check (`Got unexpected extra argument`). `Group.parse_args` inherits this through `super().parse_args`.

A parameter counts as **given** when `ctx.get_parameter_source(param.name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Every other source (`DEFAULT`, `DEFAULT_MAP`, `PROMPT`, `None`) means not given. The rule holder is any `Option` in `self.get_params(ctx)` that is given. Parameters whose source is not one of those two do not trigger their rules.

For a flag with `--flag/--no-flag`, either spelling counts as given. The option is checked by its `name`.

The requirement and conflict rules are evaluated per holder, in the order of `self.get_params(ctx)` (declaration order, with the help option last). The order does not depend on the order on the command line. For each holder:

1. Walk its `needs_options` in declared order. The first name that is not given raises the requirement error. Only that first violation is reported.
2. If no requirement failed, walk `conflicts_with_options` in declared order. The first name that is given raises the conflict error.

The rules of one holder are fully evaluated before the next holder. So a requirement error of a later holder is never raised if an earlier holder raises a conflict.

### Error messages

Both errors are `click.UsageError` raised with `ctx=ctx`. They exit with code 2 under `standalone_mode`, and the output is the usual usage error block on stderr:

```
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Option '--a' requires '--b'.
```

The messages (with `--a` and `--b` as examples) are:

- Requirement: `Option '--a' requires '--b'.`
- Conflict: `Option '--a' cannot be used together with '--b'.`

A parameter's **hint** inside the quotes is `param.opts[0]` if the parameter has `opts` (the first declared spelling exactly as written, so `-a, --alpha` gives `'-a'`). Otherwise the hint is `param.human_readable_name`. The hint is not the `get_error_hint` output (no env var suffix and no ` / ` join). A name that refers to an `Argument` therefore uses its `human_readable_name` (metavar or upper-cased name).

### Symmetric conflicts

A conflict between a pair is reported once. If `--a` declares `conflicts_with_options=['b']`, and `--b` also declares `['a']`, and both are given, the holder that comes first in declaration order raises `Option '--a' cannot be used together with '--b'.` Only that single error is raised, so there is no duplicate.

### Examples

```python
@click.command()
@click.option('--a', needs_options=['b'])
@click.option('--b')
def cli(a, b): click.echo(f'{a}|{b}')
```

| args | result |
|---|---|
| `[]` | exit 0, prints `None|None` |
| `['--b','1']` | exit 0, prints `None|1` |
| `['--a','1','--b','2']` | exit 0, prints `1|2` |
| `['--a','1']` | exit 2, `Error: Option '--a' requires '--b'.` |

A default on `--a` does not trigger the rule. With `@click.option('--a', default='x', needs_options=['b'])`, the args `[]` run normally, because the source is DEFAULT. A default on `--b` does not satisfy the requirement. With `--b` having `default='y'`, the args `['--a','1']` exit 2.

A value from an environment variable counts as given, on either side. With `--b` declared with `envvar='B'`, `['--a','1']` with `B=2` in the environment succeeds. An `--a` supplied only via its envvar and no `--b` gives the requirement error.

Conflict:

```python
@click.option('--a', conflicts_with_options=['b'])
@click.option('--b')
```

`['--a','1','--b','2']` exits 2 with `Error: Option '--a' cannot be used together with '--b'.`. Giving only one of them succeeds.

### Unknown names

Every name in `needs_options` or `conflicts_with_options` of every `Option` in `self.get_params(ctx)` must equal the `name` of some parameter in that same list. This is checked at the start of the rule check in `Command.parse_args`. It runs before any rule is evaluated, but after the parameters have been processed (so a `BadParameter` or `MissingParameter` can be raised first). It runs also when no rule would trigger, and also when no option is given. The first unknown name in params order (needs before conflicts for each holder) raises

`TypeError("Option '--a' refers to unknown parameter 'zzz'.")`

The `--a` hint is formed as above. A `TypeError` is a programmer error: it is not a `UsageError`, so click does not convert it to an exit code. `main()` lets it propagate, and `CliRunner.invoke` records it in `result.exception`. A name that refers to the option itself is valid and has no special meaning (a self-need is always satisfied when the holder is given, and a self-conflict raises the conflict error with `'--a'` twice when `--a` is given).

The unknown-name check is skipped when `resilient_parsing` is true.

### Resilient parsing

When `ctx.resilient_parsing` is `True` nothing in this feature runs: no unknown-name check, no requirement check, no conflict check. This covers shell completion.

## 3. Other interactions

- **Help output** (`--help`, usage line) is byte-identical. The feature adds no text. `--help` is eager and exits before the rule check, so `cli --a 1 --help` shows help with exit 0.
- **`required=True`:** the existing `MissingParameter` is raised during parameter processing, before the rules are checked, so it wins.
- **`multiple=True`, `nargs`, `count`:** these do not alter the definition of given. It depends only on the source, so a multiple option with a default or an empty value from the command line counts only when its source is COMMANDLINE/ENVIRONMENT. A count option not passed has source DEFAULT and is not given.
- **Feature-switch groups** (several options sharing one `name`): the source stored for the shared name after arbitration is used. The check works on names, so it uses the winning source of that name.
- **`expose_value=False` parameters:** they are looked up by `name`, which may be `""` for nameless parameters. Such parameters cannot be referenced.
- **Subcommands and groups:** names refer only to parameters of the same command. A group's options are not visible from its subcommands.
- **`default_map`:** a value from `default_map` is source DEFAULT_MAP and counts as not given.
- **Prompts:** a value obtained from a prompt has source PROMPT and counts as not given. Prompting still occurs as before.
- **Shell completion:** unchanged. Completion runs with resilient parsing.
- **`Context.invoke(cmd, ...)`, `Context.forward`:** these do not go through `parse_args`, so the rules are not enforced there.
- **`to_info_dict`:** see section 1.
- **Deprecated options:** the deprecation warning is unchanged.

## 4. Non-goals

- No `Argument` support: `needs_options` and `conflicts_with_options` exist only on `Option`. Arguments can be referenced by name but never hold rules.
- No changes to help output (no "requires" text in help).
- No accumulation of several errors: only the first violation is raised.
- No expressions, no "required if the value equals X", no groups or mutually-exclusive-set helper, no "at least one of".
- No cross-command references and no lookup by option spelling (names such as `--b` are not accepted, only `b`).
- No new exception class, no new context API, no new `ParameterSource`.
- No change to the order in which parameters are processed or callbacks are invoked.

## 5. Backwards compatibility

- Commands that do not use the new arguments behave identically, including all existing messages, exit codes, help text, completion and `to_info_dict` output other than the two extra keys on options. Existing tests that compare the full `Option.to_info_dict()` dict must be updated to include the two new keys with `[]`.
- All existing positional and keyword arguments of `Option.__init__` keep their order and defaults.
- `Command.parse_args` signature and return value are unchanged. Extra-argument handling still occurs after the new check.

## 6. Documentation

- `docs/options.md`: add a section titled `## Dependent Options` with an example for `needs_options` and one for `conflicts_with_options`, and a note on the "given" definition (command line or environment only, not defaults).
- `CHANGES.md`: add a bullet under the topmost version entry (8.5.1): "Add `needs_options` and `conflicts_with_options` to {class}`Option` to declare options that must be given together with, or cannot be given together with, another option."
- Add a `.. versionadded:: 8.5.1` note and `:param` entries for the two arguments to the `Option` docstring.
