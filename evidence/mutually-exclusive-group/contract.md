# Contract: mutually exclusive parameter sets (`click.exclusive_options`)

## 1. New public names

### `click.exclusive_options` (defined in `click.decorators`, exported from `click`)

```python
def exclusive_options(*names: str, required: bool = False) -> Callable[[FC], FC]
```

- `names`: two or more parameter names, as strings. A name is the `Parameter.name` of an option or argument of the command. This is the Python identifier, for example `a` for `--a` and `input_file` for `--input-file` or the argument `INPUT_FILE`. It is not the option spelling.
- `required` is keyword-only, defaults to `False`, and is a `bool`.
- The return value is a decorator. It returns the object it was applied to, unchanged, so decorators stack.
- The decorator can be applied in either of two places:
  1. **Above `@command` / `@group`**, directly on a `Command` (or `Group`) instance.
  2. **Below `@command` / `@group`**, on the plain function. The declaration is then carried over to the resulting command when `@command` / `@group` creates it (including via `Group.command` / `Group.group`).
  
  Both placements are interchangeable, and they can be mixed on one command.

### `Command.exclusive_sets` (new attribute)

- Every `Command` (including `Group` and subclasses) has an attribute `exclusive_sets: list[dict]`.
- It is an empty list `[]` when the feature is not used.
- Each entry is a dict `{"names": [<str>, ...], "required": <bool>}`.
  - `names` is a list of the names in the order they were passed to `exclusive_options`.
  - `required` is the `required` argument.
- Entries are appended in **application order**, which is bottom decorator first, as Python applies stacked decorators.
- Function-level declarations (placement 2) come before declarations applied afterwards to the `Command` object (placement 1).

### Introspection

- `Command.to_info_dict(ctx)` includes the key `"exclusive_sets"` **only when `exclusive_sets` is non-empty**. Its value is a list equal to `command.exclusive_sets`, using the same dict shape.
- When the feature is not used, the info dict has no such key and is exactly what it was before.
- `Group.to_info_dict` and `Context.to_info_dict` include the key wherever a nested command has sets, because they embed the command info dicts.

## 2. Normal behaviour

### What counts as "supplied"

A parameter counts as supplied if and only if `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE` after all parameters have been processed. In particular:

- Values that come from a default, `default_map`, an environment variable (explicit `envvar` or auto-envvar), or a prompt do **not** count.
- Giving the same option several times counts as one supplied parameter.
- An argument counts if at least one value was taken from the command line for it.

### Check

Each declared set is checked in `exclusive_sets` order. The first violated set raises; later sets are not examined.

For one set, let *supplied* be the names of the set that are supplied, kept in the order the names were declared in the decorator call, not in command-line order.

1. If `len(supplied) >= 2`, raise a `click.UsageError` (see section 3).
2. Otherwise, if `required` is `True` and `len(supplied) == 0`, raise a `click.UsageError`.
3. Otherwise the set passes. With `required=False` and nothing supplied, there is no error.
4. Exactly one supplied name always passes.

### When the check runs

- The check runs at the end of parsing, after every parameter of the command has been processed. This is during `Command.make_context` / `Command.main`, before the command callback runs.
- Errors raised while processing parameters happen first and take precedence. These include a `MissingParameter` for a normally required parameter, a conversion error, and an eager `--help` or `--version`, which exits before the check is reached. As a result `--help` always works, even if the command line also contains a violation.
- The check runs before the "Got unexpected extra argument(s)" error. If both apply, the exclusivity error is reported.
- When `ctx.resilient_parsing` is true, such as during shell completion, the check is skipped entirely.
- For a `Group`, the check runs when the group's own parameters are parsed, before any subcommand is resolved.

### Examples

```python
@click.command()
@click.option("--a")
@click.option("--b")
@click.option("--c")
@click.exclusive_options("a", "b", "c")
def cli(a, b, c): ...
```

- `[]` and `["--a", "1"]` run normally.
- `["--c", "1", "--a", "1"]` exits with 2. The message is `Options are mutually exclusive: '--a', '--c'.`, in declared order, listing only the supplied ones.
- `["--a", "1", "--b", "2", "--c", "3"]` produces `Options are mutually exclusive: '--a', '--b', '--c'.`

With `required=True` on the same command:

- `[]` exits with 2 and the message `One of the following is required: '--a', '--b', '--c'.`
- If `--a` has `envvar="A"` or `default="x"`, `[]` still fails, because only the command line counts.
- With `default="x"` and `required=False`, `["--b", "1"]` passes: the default of `--a` is not "supplied".

Stacked sets:

```python
@click.exclusive_options("c", "d")   # applied first, checked first
@click.exclusive_options("a", "b", required=True)   # applied second, checked second
```

- `exclusive_sets` is `[{"names": ["c", "d"], "required": False}, {"names": ["a", "b"], "required": True}]`.
- With `--c --d` and no `--a`/`--b`, the error is the mutually-exclusive error for `c`, `d`, because that set is checked first.
- A name may appear in several sets.

Arguments:

- An argument may be named in a set, for example `exclusive_options("path", "url")` with `@click.argument("path", required=False)` and `@click.option("--url")`.
- It is "supplied" if a value was given on the command line.
- Its label is quoted (see section 3).

## 3. Errors

All errors are `click.UsageError` raised with the current context. The exit code is **2** under `main` in standalone mode. The usage line, `Error: <message>`, and the usual "Try ... --help" hint are shown as for any `UsageError`.

**Mutually exclusive message** (two or more supplied):

`Options are mutually exclusive: '--a', '--b'.`

**Required message** (`required=True`, none supplied; lists **all** names of the set in declared order):

`One of the following is required: '--a', '--b'.`

**Labels.**
- Each parameter is shown in single quotes and joined with `, ` (comma plus space).
- For an option the label is its **first** declared spelling, `param.opts[0]`. For `"-a", "--aa"` declared as `@click.option("-a", "--aa")` it is `'-a'`; for `"--on/--off"` it is `'--on'`.
- For an argument the label is its `human_readable_name`, such as `'PATH'`.
- Environment variable hints are not included.
- The message ends with a period.

**Programming errors** (`TypeError`, not `UsageError`; never converted to exit codes by click):

- Fewer than two names given: `TypeError("exclusive_options() requires at least two names.")`, raised when `exclusive_options(...)` is called.
- A repeated name within one call: `TypeError("exclusive_options() got a duplicate name: 'a'.")`, raised when `exclusive_options(...)` is called, with the actual repeated name.
- A name that matches no parameter of the command: `TypeError("Unknown parameter 'x' in exclusive_options.")`. This is raised during parsing (`make_context` / `main` / `Command.parse_args`) and is not raised at decoration time, since parameters can still be added. The first unknown name in declared order is reported. This validation covers every declared set, and runs before any set is checked for violations. It is skipped when `ctx.resilient_parsing` is true. It propagates out of `main` even in standalone mode.
- Names are matched against `command.params` (the parameters declared on the command, not the automatic help option).

## 4. Edge cases

- Empty command line: no error unless some set has `required=True`.
- Case sensitivity: names are matched exactly (case-sensitive).
- Decorator order relative to `@option` / `@argument` does not matter, since names are resolved at parse time.
- `exclusive_options` applied to a function that is later turned into a command with `@command(params=[...])` or any `cls=` works the same way.
- The same function-level declaration is moved to the command, so applying `@command` twice to the same function does not duplicate it.
- Using the feature on a command that is invoked via `ctx.invoke(other_cmd, ...)` has no effect, because no parsing happens.
- Parameters with the same name sharing a slot (feature switches) are judged by the shared name's source, as given by `get_parameter_source`.
- Hidden options are still checked. If one is named in an error, its label is shown.

## 5. Non-goals

- No changes to help output or usage line (no grouping or annotation of exclusive options).
- No "at least N" / "all or none" / dependency rules, only "at most one" and "exactly one".
- No shell-completion changes.
- No new `Parameter` or `Option` keyword arguments and no new `Context` API.
- No custom message customization.
- No check at `ctx.invoke` / `Context.forward` time.
- No validation at decoration time that names exist.

## 6. Backwards compatibility

- For any command that does not use `exclusive_options`, behaviour is identical to before.
  - Parsing, help text, usage, error messages, `repr`, and `Command.to_info_dict` / `Context.to_info_dict` output are all unchanged.
  - In particular, no `"exclusive_sets"` key appears in info dicts.
- The only visible additions for such commands are the new attribute `Command.exclusive_sets` being `[]` and the new exported name `click.exclusive_options`.
- Existing decorators (`command`, `group`, `option`, `argument`) keep their signatures and behaviour.
- `@command` only picks up declarations from the function when `exclusive_options` was used below it.