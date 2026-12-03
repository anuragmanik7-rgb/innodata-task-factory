# Contract: conditional option rules (`needs_options` / `conflicts_with_options`)

## 1. New public surface

No new module, class, function or decorator, and nothing new is exported from `src/click/__init__.py`. The only additions are two keyword arguments on `click.Option` and two attributes on it. `@click.option(...)` forwards its keyword arguments to `Option`, so the same keywords work there.

### 1.1 `click.Option.__init__`

Add two keyword parameters, placed after `deprecated` and before `**attrs`:

```python
needs_options: cabc.Sequence[str] | None = None,
conflicts_with_options: cabc.Sequence[str] | None = None,
```

- Each entry is a *parameter name*, i.e. the Python identifier that `Parameter.name` holds (for example `"b"` for `--b`, or `"output_dir"` for `--output-dir`). Entries are not option spellings such as `"--b"`.
- Parameters other than `Option` cannot take these keywords. `Argument(...)` still raises its normal `TypeError` for an unexpected keyword.

### 1.2 New attributes on `Option`

- `Option.needs_options: list[str]`. It is `[]` when the argument is `None` or empty. Otherwise it is `list(argument)`, which preserves order and duplicates.
- `Option.conflicts_with_options: list[str]`. Same rules as `needs_options`.

### 1.3 Construction-time validation (in `Option.__init__`)

If either argument is a `str` (a bare string, not a sequence of strings), raise `TypeError`. The messages are exactly:

- `"'needs_options' must be a sequence of parameter names, not a string."`
- `"'conflicts_with_options' must be a sequence of parameter names, not a string."`

No other construction-time validation is done. Names are resolved later, at parse time (see 2.2).

## 2. Behaviour

### 2.1 Rule evaluation

Rules are evaluated inside `Command.parse_args`. `Group.parse_args` calls it through `super()`, so groups and subcommands are covered too.

The steps run in this order:

1. The `no_args_is_help` check (unchanged).
2. **Name validation** (2.2). It runs before the parser is built, and only when `ctx.resilient_parsing` is false.
3. The normal parse and the `handle_parse_result` loop (unchanged). The conversion of `UNSET` to `None` in `ctx.params` (unchanged).
4. **Rule check.** It runs after step 3 and *before* the existing "Got unexpected extra argument" check. It is skipped entirely when `ctx.resilient_parsing` is true.

Because step 4 comes after step 3, any error raised while processing parameters comes first: type errors, `MissingParameter`, and callback errors.

An option is *given* when `ctx.get_parameter_source(opt.name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Every other source (`DEFAULT`, `DEFAULT_MAP`, `PROMPT`, or `None`) means *not given*.

- A flag whose environment variable says false (for example `A=0`) still has source `ENVIRONMENT`, so it counts as given. Only the source is inspected, never the value.
- The same "given" test applies to the target of a rule (`b`). A default, a `default_map` entry or a prompt does not satisfy a `needs_options` entry.
- Names are looked up among `self.get_params(ctx)` by `Parameter.name`.

The check walks `self.get_params(ctx)` in order, which is declaration order with the help option last. It considers only `Option` instances that are given and have at least one rule. For each such option:

1. For each `name` in `needs_options`, in list order: if the target is not given, raise the "requires" error.
2. For each `name` in `conflicts_with_options`, in list order: if the target is given, raise the "conflict" error.

The first violation found is raised and the rest are not reported. An option that is not given has none of its rules checked.

If two options declare a conflict with each other, the first one in declaration order produces the error, so exactly one error is raised. This holds whichever order the user typed the flags in.

The error is raised with `ctx.fail(message)`, which raises `click.UsageError(message, ctx)`. The exit code is 2 in standalone mode.

### 2.2 Name validation (programmer error)

At the start of `parse_args` (step 2 above), for every `Option` in `self.get_params(ctx)` that has rules, check each entry of `needs_options` and `conflicts_with_options`:

- If no parameter of this command has that `name`, raise `TypeError` with the message `"Option '--a' refers to unknown parameter 'zzz'."`.
- If the entry equals the option's own `name`, raise `TypeError` with the message `"Option '--a' refers to itself."`.

Here `'--a'` is the hint of the declaring option (2.3) and `'zzz'` is the entry exactly as written. The `TypeError` propagates out of `main()` even in standalone mode. It is not converted to a usage error. It is not raised when `ctx.resilient_parsing` is true. `get_params()`, `to_info_dict()` and help generation never raise it.

Options are validated in declaration order, `needs_options` before `conflicts_with_options`, and the first problem found is raised.

A name may refer to an `Argument` or to any option, including the automatic help option (`_click_default_help`) and options in a feature-switch group (the shared name).

### 2.3 Hints in messages

A parameter's rule hint is built as follows:

- For an `Option`: the first entry of `opts` that starts with `--`; if there is none, `opts[0]`; if `opts` is empty, `name`.
- For an `Argument`: `human_readable_name` (its metavar, or the upper-cased name).

Examples: `@option("-a", "--alpha")` gives `--alpha`. `@option("--shout/--no-shout")` gives `--shout`. `@option("-x")` gives `-x`. `Argument("src")` gives `SRC`.

The hint does not include `show_envvar` text and does not use `get_error_hint`.

In the messages, the hint of the declaring option appears as `'<hint>'` and the hint of the target as `'<hint>'`, both wrapped in single quotes.

### 2.4 Messages (exact)

- Requirement: `"Option '--a' requires '--b'."`
- Conflict: `"Option '--a' cannot be used together with '--b'."`

In standalone mode the output (stderr) ends with `Error: Option '--a' requires '--b'.`. The preceding usage lines are the normal `UsageError` output.

### 2.5 Examples

```python
@click.command()
@click.option("--a", needs_options=["b"])
@click.option("--b")
def cli(a, b): ...
```

| args | result |
|---|---|
| `[]` | runs (a is not given, so no check) |
| `["--a", "1"]` | exit 2, `Error: Option '--a' requires '--b'.` |
| `["--a", "1", "--b", "2"]` | runs |
| `["--b", "2"]` | runs |
| `["--a", "1"]` with env `B=2` and `@option("--b", envvar="B")` | runs (ENVIRONMENT satisfies it) |

- `@option("--a", default="x", needs_options=["b"])` run with no args: runs. A default on `--a` does not trigger the rule.
- `@option("--b", default="x")` and `--a 1`: fails with the requirement error. A default on `--b` does not satisfy the requirement.
- `--a` from `default_map` is not given, so no rule fires.
- `@option("--a", conflicts_with_options=["b"])` with `--a 1 --b 2`: exit 2, `Error: Option '--a' cannot be used together with '--b'.` With only one of them, it runs.
- `needs_options=["b", "c"]` with only `--a` given: the error names `--b`. With `--b` given: the error names `--c`.
- `--a` declares both `needs_options=["b"]` and `conflicts_with_options=["c"]`, with `--b` missing and `--c` given: the requirement error is raised, because needs is checked first.
- Mutual conflict: `--a` with `conflicts_with_options=["b"]` and `--b` with `conflicts_with_options=["a"]`, given `--b 1 --a 2`: a single error, `Option '--a' cannot be used together with '--b'.` (`--a` is declared first.)
- Rule targeting an argument: `@option("--a", needs_options=["src"])` plus `@argument("src", required=False)`. `--a 1` with no argument fails with `Option '--a' requires 'SRC'.`
- Rules apply per command. A rule in a group's option does not see the subcommand's options.

### 2.6 Interactions

- **`required=True`:** a missing required parameter raises `MissingParameter` first (step 3 precedes step 4), not the rule error.
- **`multiple=True`:** an option is given if it appeared at least once or its envvar produced a value. `source` is the only test, so emptiness is irrelevant.
- **Counts and flags:** `count=True` and flags follow the same source test. An unpassed `-v` has source `DEFAULT`, so it is not given.
- **Feature-switch groups (shared name):** the source is stored per *name*, so "given" is evaluated by name. A `needs_options` entry naming the shared name is satisfied if the winning slot came from COMMANDLINE or ENVIRONMENT.
- **`resilient_parsing=True` (for example shell completion):** no rule check and no name validation. Nothing is raised.
- **`Context.invoke` / `Context.forward`:** they do not go through `parse_args`, so rules are not enforced there.
- **`--help`:** the eager help callback exits during step 3, so rules are never evaluated and no rule error appears when `--help` is given.
- **Help text, usage line, `repr`, shell completion:** all unchanged. Rules are not shown in help.

### 2.7 `to_info_dict`

`Option.to_info_dict()` adds the keys `"needs_options"` and `"conflicts_with_options"` (each a `list[str]`, copies of the attributes) **only when at least one of the two lists is non-empty**. When that is true, both keys are present, and an unused list appears as `[]`. When both lists are empty, the dict is byte-for-byte identical to the current output. `Command.to_info_dict` and `Context.to_info_dict` are unchanged apart from containing those option dicts.

## 3. Non-goals

- No rules for `Argument`s as the declaring parameter.
- No `required_if` / value-conditional rules, "at least one of" or "exactly one of" groups, or rule inheritance.
- No automatic symmetry: `needs_options` and `conflicts_with_options` are not mirrored on the target.
- No help-text annotation, no shell-completion changes, no new exception class, no new `ParameterSource`.
- No checking of rule targets at `Command` construction time or in `get_params`.
- No transitive resolution of requirements.
- No re-export or new decorator.
- No enforcement through `Context.invoke` / `forward`.

## 4. Backwards compatibility

- Code that does not pass the new keywords behaves exactly as before. `parse_args` merely iterates over parameters that have empty rule lists, which has no effect, and raises nothing.
- `to_info_dict()` output, help output, `repr`, error messages and exit codes are unchanged for commands that do not use the feature.
- The new keyword names are not in `Option.__init__`'s signature or its `**attrs` today, and the `Parameter` constructor is untouched. Existing subclasses that pass `**attrs` through keep working.
- Existing tests must pass unmodified.

## 5. Documentation

Add a section "Dependent and conflicting options" to `docs/options.md`, covering both keywords, the given-sources rule, the messages and the resilient-parsing note. Add a `CHANGES.md` entry in a new, unreleased top section (`## Version 8.6.0`, `Unreleased`) mentioning `needs_options` and `conflicts_with_options`.
