# Add `click.exclusive_options` for mutually exclusive parameter sets

Click has no built-in way to say "at most one of these options may be given" or "exactly one of these must be given". Users write manual checks in the callback or build custom `Option` subclasses. That puts the error after parsing and gives inconsistent messages, and `--help` and shell completion have to be handled by hand. A declarative decorator would make this common pattern simple and consistent.

## Proposal

Add `click.exclusive_options(*names: str, required: bool = False)`. It takes two or more parameter names (strings). A name is the `Parameter.name` of an option or argument, such as `input_file` for `--input-file` or the argument `INPUT_FILE`, not the option spelling. `required` is keyword-only and defaults to `False`. It returns a decorator that returns the object it was applied to unchanged, so it stacks with other decorators.

It can be applied either above `@command`/`@group` (on the `Command` or `Group` object) or below them (on the plain function). In the second case the declaration is carried over to the command that `@command`/`@group` creates, including via `Group.command` and `Group.group`. The two placements are interchangeable and can be mixed on one command.

Every command gets a new attribute `exclusive_sets`, a list. It is `[]` when the feature is unused. Each entry is `{"names": [...], "required": <bool>}`, with names in the order passed. Entries are in application order (bottom decorator first). Declarations made on the function come before those applied afterwards to the command object. Applying `@command` twice to the same function must not duplicate entries.

```python
@click.command()
@click.option("--a")
@click.option("--b")
@click.option("--c")
@click.exclusive_options("a", "b", "c")
def cli(a, b, c): ...
```

```
$ cli --c 1 --a 1
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Options are mutually exclusive: '--a', '--c'.
```

(exit code 2). With `required=True`, an empty command line gives `Error: One of the following is required: '--a', '--b', '--c'.`

## Behaviour

- **What counts as supplied:** a parameter is supplied only if `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE`. Defaults, `default_map`, environment variables and prompts do not count. Repeating one option counts once. An argument counts if at least one value came from the command line. So with `required=True`, an option that has an `envvar` or `default` still fails on an empty command line. Parameters that share a name are judged by that name's source.
- **Check:** sets are checked in `exclusive_sets` order and the first violation raises. If two or more names of a set are supplied, a `click.UsageError` is raised. Otherwise, if `required` is true and none is supplied, a `UsageError` is raised. Exactly one supplied always passes. With `required=False` and nothing supplied there is no error. A name may appear in several sets.
- **Messages** (exit code 2 under `main`, shown like any usage error):
  - `Options are mutually exclusive: '--a', '--b'.` lists only the supplied names, in declared order (not command-line order).
  - `One of the following is required: '--a', '--b'.` lists all names of the set in declared order.
  - Each label is single-quoted, and labels are joined by `, `. An option's label is its first declared spelling (`'-a'` for `@click.option("-a", "--aa")`, `'--on'` for `--on/--off`). An argument's label is its human readable name, such as `'PATH'`. Hidden options are still checked and labelled normally.
- **Timing:** the check runs once all parameters are processed, before the callback runs. Errors from processing parameters take precedence (missing required parameter, conversion errors), and eager `--help`/`--version` exit before the check, so `--help` always works. The check runs before the "Got unexpected extra argument(s)" error, so the exclusivity error wins if both apply. For a `Group` it runs when the group's own parameters are parsed, before any subcommand is resolved. It is skipped entirely when `ctx.resilient_parsing` is true. It does not apply to `ctx.invoke`, since nothing is parsed.
- **Programming errors** are `TypeError`, not `UsageError`, and propagate out of `main` even in standalone mode:
  - Fewer than two names, raised when `exclusive_options(...)` is called: `exclusive_options() requires at least two names.`
  - A repeated name in one call, raised at the same time: `exclusive_options() got a duplicate name: 'a'.` (with the actual name).
  - A name matching no parameter in the command's `params` (the automatic help option is not included): `Unknown parameter 'x' in exclusive_options.` This is raised during parsing, not at decoration time, so parameters can be added later and decorator order relative to `@option`/`@argument` does not matter. It covers every declared set and happens before any violation check. The first unknown name in declared order is reported. It is skipped when `ctx.resilient_parsing` is true. Names are case-sensitive.
- **Introspection:** `Command.to_info_dict(ctx)` has an `"exclusive_sets"` key, equal to `command.exclusive_sets`, only when it is non-empty. Group and context info dicts include it wherever a nested command has sets.
- It works with `@command(params=[...])` and custom `cls=`.

Out of scope: changes to help or usage output, other rule types (at least N, all-or-none, dependencies), custom messages, completion changes, and new `Parameter`/`Option`/`Context` arguments.

## Compatibility

Commands that do not use `exclusive_options` behave exactly as before, with no `"exclusive_sets"` key in info dicts. The only visible additions are `Command.exclusive_sets` being `[]` and the new `click.exclusive_options` export. Existing tests must keep passing.
