Add `needs_options` and `conflicts_with_options` to `click.Option`

Today click has no declarative way to say "this option only makes sense together with that one" or "these two options cannot be combined". Authors write the check by hand inside the command body, which runs after parsing and produces inconsistent error messages. This request adds two keyword arguments on `click.Option` (also usable through `@click.option(...)`, which forwards its keywords to `Option`) that declare such rules. Click enforces them during `Command.parse_args` with a standard usage error.

## Requirements

### New keyword arguments

`click.Option.__init__` accepts two new keyword parameters, placed after `deprecated` and before `**attrs`:

```python
needs_options: cabc.Sequence[str] | None = None,
conflicts_with_options: cabc.Sequence[str] | None = None,
```

- Each entry is a parameter name, i.e. the value of `Parameter.name` (for example `"b"` for `--b`, `"output_dir"` for `--output-dir`). Entries are not option spellings such as `"--b"`.
- `Argument` does not gain these keywords; `click.Argument(["src"], needs_options=["b"])` keeps raising its normal `TypeError` for an unexpected keyword.
- Nothing new is exported from `click/__init__.py`.

### New attributes

- `Option.needs_options` and `Option.conflicts_with_options` are both `list[str]`.
- Each is `[]` when the argument is `None` or empty. Otherwise it is `list(argument)`, preserving order and duplicates (for example `("b", "c", "b")` gives `["b", "c", "b"]`).

### Construction-time validation

If either argument is a `str` (a bare string rather than a sequence of strings), `Option.__init__` raises `TypeError` with exactly one of these messages:

- `'needs_options' must be a sequence of parameter names, not a string.`
- `'conflicts_with_options' must be a sequence of parameter names, not a string.`

No other validation happens at construction time. Names are resolved at parse time.

### When rules are evaluated

Rules are evaluated inside `Command.parse_args` (groups and subcommands are covered because `Group.parse_args` calls it through `super()`). The order of steps is:

1. The existing `no_args_is_help` check (unchanged).
2. Name validation (see below). Runs before the parser is built, and only when `ctx.resilient_parsing` is false. It runs regardless of which options were given, so an unknown name raises even when the command is invoked with no arguments.
3. The normal parsing and `handle_parse_result` loop, including the existing conversion of `UNSET` to `None` in `ctx.params` (unchanged).
4. The rule check. It runs after step 3 and before the existing "Got unexpected extra argument" error. It is skipped entirely when `ctx.resilient_parsing` is true.

Since step 4 follows step 3, errors raised while processing parameters (type errors, `MissingParameter`, callback errors) come first. For example, a missing `required=True` option reports `Missing option ...` rather than a rule error, and the output of that failure does not contain a rule error message.

### What counts as "given"

A parameter is given when `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Any other source (`DEFAULT`, `DEFAULT_MAP`, `PROMPT`, or `None`) means not given. Only the source is inspected, never the value:

- A flag whose environment variable is set to a false value (e.g. `A=0`) still has source `ENVIRONMENT`, so it counts as given, even with no command line arguments.
- The same test applies to rule targets. A default, a `default_map` entry (for example one supplied via `CliRunner.invoke(..., default_map=...)`) or a prompt does not satisfy a `needs_options` entry, and a `default_map` entry for the declaring option does not trigger its rules.
- `multiple=True` options are given if they appeared at least once or their envvar produced a value; an unpassed one (value `()`, source `DEFAULT`) is not given. `count=True` options and flags follow the same source test; an unpassed `-v` is not given. For example, with `-v` (count, `needs_options=["m"]`) and `--m` (multiple): no args runs; `-v` alone fails with exit code 2; `-v --m x` runs.
- For feature-switch groups (several options sharing one name), source is tracked per name, so "given" is evaluated by name.

Targets are looked up among `self.get_params(ctx)` by `Parameter.name`. A target may be an `Argument`, any option, the automatic help option (`_click_default_help`), or the shared name of a feature-switch group.

### Rule check (step 4)

Walk `self.get_params(ctx)` in order (declaration order, with the help option last). Consider only `Option` instances that are given and have at least one rule. For each such option:

1. For each name in `needs_options`, in list order: if that target is not given, fail with the requirement error.
2. For each name in `conflicts_with_options`, in list order: if that target is given, fail with the conflict error.

The first violation found is raised; later ones are not reported. An option that is not given has none of its rules checked. Needs are checked before conflicts for the same option, so if both a requirement and a conflict are violated, only the requirement error appears (the output does not contain the conflict message).

If two options declare a conflict with each other, the one declared first produces the error, so exactly one error is reported regardless of the order the user typed the flags (the other option's message does not appear).

Errors are raised via `ctx.fail(message)` (a `click.UsageError` with the context), so the exit code is 2 in standalone mode. The normal usage lines (starting with `Usage:`) precede the `Error: ...` line; everything goes to stderr, and the error line is the last line of it.

### Messages

- Requirement: `Option '--a' requires '--b'.`
- Conflict: `Option '--a' cannot be used together with '--b'.`

In standalone mode stderr ends with, e.g., `Error: Option '--a' requires '--b'.` Under `click.testing.CliRunner`, where stderr is mixed into the result output by default, the output therefore contains both the `Usage:` text and the `Error: ...` line. Rule errors are `click.UsageError` instances, so non-standalone callers can catch them as such.

### Hints used in messages

The hint for a parameter:

- For an `Option`: the first entry of `opts` that starts with `--`; if none, `opts[0]`; if `opts` is empty, the `name`.
- For an `Argument`: its `human_readable_name` (the metavar, or the upper-cased name).

Examples: `@option("-a", "--alpha")` gives `--alpha`; `@option("--shout/--no-shout")` gives `--shout`; `@option("-x")` gives `-x`; `Argument("src")` gives `SRC`. The hint does not include envvar text and does not use `get_error_hint`. In messages, both the declaring option's hint and the target's hint are wrapped in single quotes.

### Name validation (programmer errors)

At step 2, for every `Option` in `self.get_params(ctx)` that has rules, check each entry of `needs_options` first, then `conflicts_with_options`, in declaration order of options; the first problem found is raised:

- If no parameter of this command has that name: `TypeError("Option '--a' refers to unknown parameter 'zzz'.")`
- If the entry equals the option's own name: `TypeError("Option '--a' refers to itself.")`

`'--a'` is the declaring option's hint and `'zzz'` is the entry exactly as written. This is a plain `TypeError`: it propagates out of `main()` even in standalone mode and is not converted to a usage error (under `CliRunner.invoke` it is available as the result's `exception`). It is not raised when `ctx.resilient_parsing` is true. `get_params()`, `to_info_dict()` and help generation never raise it.

### Other interactions

- Rules apply per command. A group's option rule does not see its subcommand's options, and vice versa. For example, a group option `--a` with `needs_options=["b"]` and a group option `--b` still fails with the requirement error when `--b` is only passed to a subcommand.
- `resilient_parsing=True` (e.g. shell completion, or `make_context(..., resilient_parsing=True)`): no name validation and no rule check, even with unknown names or violated rules; nothing is raised, and parsed values are still produced normally (e.g. `--a 1` yields `ctx.params["a"] == "1"`).
- `Context.invoke` / `Context.forward` do not go through `parse_args`, so rules are not enforced there.
- `--help` exits during step 3 with exit code 0 and normal help output, so rules are never evaluated and no rule error appears. Click's own help output is unchanged by this feature and rules are not mentioned in it.
- Help text, usage line, `repr` and shell completion are unchanged; rules are not shown in help.
- A command with no rules behaves as before: for example, `--a 1` on a command with plain `--a` and `--b` options exits 0 and the command body sees `a="1"`, `b=None`.

### `to_info_dict`

`Option.to_info_dict()` adds the keys `"needs_options"` and `"conflicts_with_options"` (each a `list[str]`, copies of the attributes) only when at least one list is non-empty. When that happens both keys are present, with `[]` for the unused one. When both are empty, the dict is identical to the current output.

## Examples

```python
@click.command()
@click.option("--a", needs_options=["b"])
@click.option("--b")
def cli(a, b): ...
```

| args | result |
|---|---|
| (none) | runs |
| `--a 1` | exit 2, `Error: Option '--a' requires '--b'.` |
| `--a 1 --b 2` | runs |
| `--b 2` | runs |

- With `@option("--b", envvar="B")` and `B=2` in the environment, `--a 1` runs.
- `@option("--a", default="x", needs_options=["b"])` with no args runs (a default does not trigger the rule).
- `@option("--b", default="x")` with `--a 1` fails with the requirement error.
- `@option("--a", conflicts_with_options=["b"])` with `--a 1 --b 2`: exit 2, `Error: Option '--a' cannot be used together with '--b'.` With only one of them it runs.
- `needs_options=["b", "c"]` with only `--a`: error names `--b`; with `--a --b`: error names `--c`.
- `--a` with `needs_options=["b"]` and `conflicts_with_options=["c"]`, given `--a --c` and no `--b`: the requirement error is raised.
- Mutual conflict (`--a` and `--b` each conflicting with the other), given `--b 1 --a 2`: only `Option '--a' cannot be used together with '--b'.`
- `@option("--a", needs_options=["src"])` with `@argument("src", required=False)`: `--a 1` without the argument fails with `Option '--a' requires 'SRC'.`; `--a 1 f` runs.
- `--a 1 extra` on a command that takes no arguments and where `--a` needs a missing `--b` reports the requirement error, not the unexpected-extra-argument error.

## Constraints

- Do not modify or delete existing tests; existing tests must pass unchanged.
- Commands that do not use the new keywords must behave exactly as before (info dicts, help, repr, errors, exit codes).
- Keep the change focused; follow the project's style (type annotations, docstrings, `from __future__ import annotations`). Existing `Option` subclasses that pass `**attrs` through must keep working.
- Out of scope: rules declared on `Argument`s, value-conditional or "at least one/exactly one of" rules, automatic symmetry, help-text or completion changes, new exception classes or `ParameterSource` values, transitive requirements, enforcement through `invoke`/`forward`.
- Documentation: add a section titled "Dependent and conflicting options" to `docs/options.md` covering both keywords, the rule for what counts as given, the messages and the resilient-parsing note. Add an entry to `CHANGES.md` in a new unreleased top section (`## Version 8.6.0`, `Unreleased`) mentioning `needs_options` and `conflicts_with_options`.
