Add `needs_options` and `conflicts_with_options` to `click.Option`

Some commands have options that only make sense together (`--a` needs `--b`) or that exclude each other (`--a` and `--b`). Today this has to be checked by hand inside the command function or in callbacks. By then, parameter processing is finished and the error does not look like a normal click usage error. This request adds declarative support on `Option` so that click reports these violations as ordinary usage errors.

## Requirements

### New arguments and attributes

`click.core.Option.__init__` gains two keyword parameters, placed after `deprecated` and before `**attrs`:

- `needs_options: cabc.Sequence[str] | None = None`
- `conflicts_with_options: cabc.Sequence[str] | None = None`

All existing parameters keep their order and defaults. Both are also accepted through `@click.option(...)`.

- Each value is a sequence of parameter **names**, meaning the `Parameter.name` of another parameter of the same command (for example `"b"` for `--b`, `"output_file"` for `--output-file`, `"v"` for an option declared as `"-v", "--v"`, using click's normal name inference). Option spellings such as `"--b"` are not accepted as references.
- `None` is stored as `[]`. Otherwise the value is stored as `list(value)`, keeping declared order and duplicates. The attributes are `self.needs_options` and `self.conflicts_with_options`, both `list[str]`.
- If either argument is a `str` or `bytes`, `__init__` raises `TypeError` with exactly one of these messages:
  - `'needs_options' must be a sequence of parameter names, not a string.`
  - `'conflicts_with_options' must be a sequence of parameter names, not a string.`
- Elements are not validated at construction time.
- `Option.to_info_dict()` gains the keys `"needs_options"` and `"conflicts_with_options"`, each a list copy of the attribute (`[]` when unset). All other keys are unchanged. `Argument` and `Parameter.to_info_dict` are unchanged (an Argument's info dict has no such keys). Arguments cannot hold rules, but they can be referenced by name.
- Nothing new is exported from `click/__init__.py`.

### When the rules are checked

The check happens inside `Command.parse_args`, after every parameter has been processed (the loop calling `handle_parse_result`) and after the existing UNSET to None conversion, and **before** the "Got unexpected extra argument" check. It runs when the command that owns the options parses its own arguments: a group's rules run when the group parses, a subcommand's rules when that subcommand parses. `Group` inherits this behaviour. Errors raised while processing parameters (for example a `MissingParameter` for `required=True`, or a `BadParameter`) therefore win over this feature. `--help` is eager and exits before the check, so `cli --a 1 --help` still shows help and exits 0. Help output is unchanged and gets no new text.

When `ctx.resilient_parsing` is true, nothing in this feature runs (no unknown-name check, no requirement check, no conflict check).

### Definition of "given"

A parameter is **given** if `ctx.get_parameter_source(param.name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Any other source (`DEFAULT`, `DEFAULT_MAP`, `PROMPT`, or none) means not given. Consequences:

- A default on the holder does not trigger its rules. A default on a referenced option does not satisfy a requirement.
- Environment variable values count as given on either side.
- Values from `default_map` do not count as given. Values obtained from a prompt do not count as given either: an option with `prompt=True` that is filled in by the prompt is not given, so its rules do not trigger (for example the command still runs and exits 0). Prompting itself still happens as before.
- For `--flag/--no-flag`, either spelling counts as given.
- A `count` option that was not passed has source DEFAULT, so it is not given. For example, with `--a` declared with `needs_options=["v"]` and `-v, --v` declared with `count=True`, running `--a 1` without `-v` fails with `Option '--a' requires '-v'.` (the name of that option is `v`, and its hint is its first declared spelling `-v`). `multiple` and `nargs` do not change the definition, which depends only on the source.
- For options sharing one `name` (feature switches), the source recorded for that name is used.

A **holder** is any `Option` in `self.get_params(ctx)` that is given.

### Unknown names

This check covers **every** `Option` in `self.get_params(ctx)`, whether or not it is given (not only holders). It is the first step of the rule check, performed before any requirement or conflict rule is evaluated, and after parameter processing. For each such option, in `get_params` order, check its `needs_options` first and then its `conflicts_with_options`. Every name must equal the `name` of some parameter in that same list. It runs even if no option at all is given (for example with empty arguments) and no rule would trigger. The first unknown name raises:

`TypeError("Option '--a' refers to unknown parameter 'zzz'.")`

where `'--a'` is the hint of the option holding the bad reference (hint rules below). This is a programmer error, not a `UsageError`. It propagates out of `main()` and appears in `CliRunner.invoke(...).exception`. Names refer only to parameters of the same command, so a subcommand cannot reference its group's options: even if the group option was given, the subcommand's reference to it is an unknown name and the `TypeError` is raised when the subcommand parses. Parameters with an empty name cannot be referenced.

A name referring to the option itself is valid. A self-need is always satisfied when the option is given. A self-conflict raises the conflict error, with the option's hint twice, when the option is given.

### Evaluation order and errors

After the unknown-name check, holders are evaluated in the order of `self.get_params(ctx)` (declaration order, help option last), not command-line order. Each holder's rules are fully evaluated before the next holder's:

1. Walk its `needs_options` in declared order. The first name that is not given raises the requirement error.
2. Only if no requirement failed, walk `conflicts_with_options` in declared order. The first name that is given raises the conflict error.

Only the first violation is ever raised. So a later holder's requirement error never appears if an earlier holder raises a conflict. Duplicate names in a list have no extra effect.

Both errors are `click.UsageError` raised with `ctx=ctx`. In standalone mode they exit with code 2 and print the usual usage block, for example:

```
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Option '--a' requires '--b'.
```

Messages:

- Requirement: `Option '--a' requires '--b'.`
- Conflict: `Option '--a' cannot be used together with '--b'.`

A parameter's hint inside the quotes is `param.opts[0]` if it has `opts` (the first declared spelling exactly as written, so `-a, --alpha` gives `'-a'`, and `"-v", "--v"` gives `'-v'`). Otherwise it is `param.human_readable_name`. This applies to Arguments (for example `'src'` for an argument named `src`). Do not use `get_error_hint`, so there is no env var suffix and no `" / "` join.

Symmetric conflicts are reported once. If `--a` and `--b` each declare the other and both are given, only the first holder in declaration order raises. If `--b` is declared first, the message is `Option '--b' cannot be used together with '--a'.`

`Context.invoke` and `Context.forward` do not go through `parse_args`, so the rules are not enforced there.

## Examples

```python
@click.command()
@click.option('--a', needs_options=['b'])
@click.option('--b')
def cli(a, b): click.echo(f'{a}|{b}')
```

- `[]` prints `None|None` (exit 0)
- `['--b','1']` prints `None|1`
- `['--a','1','--b','2']` and `['--b','2','--a','1']` print `1|2`
- `['--a','1']` exits 2 with `Error: Option '--a' requires '--b'.`
- `['--a','1','extra']` gives the requirement error, not the extra-argument error.

```python
@click.option('--a', conflicts_with_options=['b'])
@click.option('--b')
```

`--a 1 --b 2` exits 2 with `Error: Option '--a' cannot be used together with '--b'.`. Giving only one of them succeeds.

```python
@click.option('--a', needs_options=['zzz'])
```

Even with no arguments, this raises `TypeError("Option '--a' refers to unknown parameter 'zzz'.")`.

## Constraints

- Do not modify or delete existing tests, except that existing tests comparing a full `Option.to_info_dict()` must be updated to include the two new keys with `[]`.
- Commands that do not use the new arguments behave exactly as before.
- Keep the change focused. Follow project style (type annotations, docstrings, `from __future__ import annotations`).
- Add a `.. versionadded:: 8.5.1` note and `:param` entries for both arguments to the `Option` docstring.
- Docs: add a `## Dependent Options` section to `docs/options.md` with one example for each argument and a note that "given" means command line or environment only, not defaults.
- Changelog: add this bullet under the topmost version entry (8.5.1) in `CHANGES.md`: "Add `needs_options` and `conflicts_with_options` to {class}`Option` to declare options that must be given together with, or cannot be given together with, another option."
