Add `pass_parent_context` and `pass_ancestor_param` decorators

When a subcommand needs something from an enclosing group, it currently has to reach into `click.get_current_context().parent.params[...]` by hand, or stash the value in `ctx.obj`. This is repetitive, and it fails with an unhelpful `AttributeError` or `KeyError` when the command is not nested as expected. Click already has `pass_context`, `pass_obj` and `make_pass_decorator` for injecting context state. This request adds two sibling decorators. One injects the parent context. The other injects a single parameter value taken from the nearest ancestor context that defines it.

## Requirements

Both decorators are public and importable from the top-level package as `click.pass_parent_context` and `click.pass_ancestor_param`. They are defined in the decorators module and re-exported in the same way as the other decorators.

### `click.pass_parent_context`

Signature: `pass_parent_context(f)`. It is used bare, as `@click.pass_parent_context`, with no parentheses.

It returns a wrapper around `f`. The wrapper copies `__name__`, `__doc__`, `__wrapped__` and `__dict__` from `f`, as `functools.update_wrapper` does. When the wrapper is called, it does the following:

1. It gets the current context.
2. If the current context has no parent (`ctx.parent is None`), it raises `RuntimeError("Context has no parent.")`.
3. Otherwise it calls `f` through `ctx.invoke`, passing the parent context as the first positional argument, followed by any other positional arguments and all keyword arguments the wrapper received.

### `click.pass_ancestor_param`

Signature: `pass_ancestor_param(name: str, *, default=<private sentinel>)`. It is used with arguments, as `@click.pass_ancestor_param("verbose")`. `name` is required. `default` is keyword-only.

The default of `default` is a private module-level sentinel object in the decorators module. It is not exported, and it must be a new object of its own, not an existing click sentinel. It is compared by identity, so an explicit `default=None` counts as a supplied default.

The returned decorator wraps `f` with `update_wrapper` (name, doc, `__wrapped__` and `__dict__` are preserved). When the wrapper is called, it does the following:

1. It gets the current context.
2. It walks the ancestors, starting with `ctx.parent`, then that context's parent, and so on until there are none left. The current context itself is never searched.
3. At each ancestor, if `name` is a key in that context's `params` dict, the value is `params[name]` and the search stops. The nearest ancestor wins.
4. If nothing was found and a default was supplied, the default is the value.
5. If nothing was found and no default was supplied, it raises `RuntimeError` with the message `No ancestor context has parameter 'NAME'.`, where NAME is the name inserted with plain single quotes (not `repr`). For example: `No ancestor context has parameter 'verbose'.`
6. Otherwise it calls `f` through `ctx.invoke`, with the value as the first positional argument, followed by any other positional arguments and all keyword arguments the wrapper received.

### Behaviour details

- A value that is found is never replaced by the default, even if it is `None`, `0`, `""` or `False`. A key present in `params` with value `None` counts as found, and the very same object is passed on.
- `default=None` is honoured: `None` is injected and no error is raised.
- Names are matched exactly and case-sensitively against the keys of `ctx.params`, which are the Python parameter names. For example, `--dry-run` is stored as `dry_run`. `"dry-run"` and `"DRY_RUN"` do not match it.
- An empty string name never matches anything. The default is used, or the error is raised (the message is then `No ancestor context has parameter ''.`). No validation of `name` is done.
- Options declared with `expose_value=False` are never stored in `ctx.params`, so they are not found. The default is used, or the error is raised.
- In a root command (no parent), `pass_parent_context` raises the error above. `pass_ancestor_param("a", default=5)` injects 5, and without a default it raises the error.
- With three nested levels (`root` > `mid` > `leaf`), `pass_parent_context` in `leaf` gives the `mid` context. `pass_ancestor_param("x")` searches `mid` first, then `root`. If both define `x`, the value from `mid` is used. If only `root` defines it, the value from `root` is used.
- The values are those already resolved in `ctx.params`, so `multiple=True` options (a tuple), environment variables and option defaults on the group work as usual.
- Both decorators can be stacked with `@click.option`, in either order relative to the decorator, in the same way as `pass_obj`. The injected value comes first, and the option values follow as keyword arguments. For example, `def sub(verbose, count)`.
- The current context's own params are never searched. With `@click.option("--own")` on the command and `@click.pass_ancestor_param("own", default="x")`, the injected value is `"x"` (if no ancestor defines `own`), while the option value still arrives as the keyword argument `own`.
- Both decorators can be stacked with each other and with `pass_context` and `pass_obj`, the same way `make_pass_decorator` results can. Each decorator prepends its value to the positional arguments it receives from the wrapper above it, and the decorator closest to the function is applied last in the chain of calls. The practical result is that the decorator written lowest (closest to `def`) supplies the FIRST positional argument of the function, and decorators written higher supply later positional arguments, in bottom-to-top order. Examples:
  - `@click.pass_parent_context` above `@click.pass_ancestor_param("x")` gives `def leaf(x, parent)`.
  - `@click.pass_obj` above `@click.pass_ancestor_param("verbose")` gives `def sub(verbose, obj)`.
  - `@click.pass_ancestor_param("tag")` above `@click.pass_ancestor_param("level")` gives `def sub(level, tag)`.
  - In general, reading the decorators from the bottom up gives the order of the injected positional parameters from left to right. This also works with environment variables set via `CliRunner(env=...)` for the group's options.
- The errors are plain `RuntimeError` instances and are not converted into usage errors. Under `CliRunner.invoke`, `result.exception` is that `RuntimeError` (its type is exactly `RuntimeError`) and `result.exit_code == 1`. When a wrapper is called directly inside `with ctx:`, the `RuntimeError` propagates.
- The decorators add no parameters to the command. The `--help` output (usage line, option list and docstring text), shell completion and `to_info_dict` are identical to those of the same command without the decorators, apart from the command name itself. The extra positional argument of the decorated function does not appear in help or in `to_info_dict` params.

## Examples

```python
@click.group()
@click.option("--verbose", is_flag=True)
def cli(verbose): pass

@cli.command()
@click.pass_ancestor_param("verbose")
def sub(verbose):
    click.echo(f"v={verbose}")

@cli.command()
@click.pass_parent_context
def sub2(parent):
    click.echo(parent.command.name + ":" + str(parent.params["verbose"]))
```

- `cli --verbose sub` prints `v=True`, and `cli sub` prints `v=False`.
- `cli --verbose sub2` prints `cli:True`.

```python
@cli.command()
@click.pass_ancestor_param("verbose")
@click.option("--count", type=int, default=1)
def sub3(verbose, count): ...
```

`cli --verbose sub3 --count 3` calls `sub3(True, count=3)`.

```python
@mid.command()
@click.pass_parent_context
@click.pass_ancestor_param("x")
def leaf(x, parent): ...
```

```python
@click.command()
@click.pass_ancestor_param("a", default=None)
def cmd(a): ...   # a is None
```

## Documentation and changelog

- Add a short subsection to `docs/commands-and-groups.md`, under the Context Object section. It describes both decorators with an example in a plain `python` code block (not an executable eval-rst block).
- Add an entry at the top of the current unreleased section of `CHANGES.md`, for example: ``Add {func}`pass_parent_context` and {func}`pass_ancestor_param` decorators.``

## Constraints

- Do not modify or delete existing tests.
- Existing behaviour must stay unchanged: no existing function, decorator, `to_info_dict()` result, help text, repr or error message may change. The only additions are the two new public names.
- Do not search `ctx.meta`, `ctx.obj` or `default_map`. Do not search the current context's own params. Do not add dotted names, multiple names, callable defaults, a bare `@click.pass_ancestor_param` form, or any change to `Context`.
- Keep the change focused. Follow the project's style: type annotations, `from __future__ import annotations`, and docstrings on the new public functions.
