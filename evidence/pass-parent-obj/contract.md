# Contract: `pass_parent_context` and `pass_ancestor_param`

## 1. New public names

Both live in `src/click/decorators.py` and are re-exported from `src/click/__init__.py` as `click.pass_parent_context` and `click.pass_ancestor_param` (using the `from .decorators import X as X` style).

### `click.pass_parent_context`
```python
def pass_parent_context(f: Callable[Concatenate[Context, P], R]) -> Callable[P, R]
```
Used bare: `@click.pass_parent_context` (no parentheses). Returns a wrapper whose `__name__`, `__doc__`, `__wrapped__` and `__dict__` are copied with `functools.update_wrapper`. When the wrapper is called it does:
1. `ctx = get_current_context()`
2. if `ctx.parent is None`: `raise RuntimeError("Context has no parent.")`
3. `return ctx.invoke(f, ctx.parent, *args, **kwargs)`

The parent context is injected as the first positional argument, before any other positional arguments.

### `click.pass_ancestor_param`
```python
def pass_ancestor_param(
    name: str, *, default: Any = UNSET
) -> Callable[[Callable[Concatenate[Any, P], R]], Callable[P, R]]
```
Used with arguments: `@click.pass_ancestor_param("verbose")`. `name` is a required positional (or keyword) parameter. `default` is keyword-only.

`UNSET` here is a private, module-level sentinel in `decorators.py`, `_UNSET = object()`, used as the default of `default`. It is not exported. Do not use or depend on any existing click sentinel. Because the sentinel is compared by identity, `default=None` counts as a supplied default.

The returned decorator wraps `f` using `update_wrapper`. At call time the wrapper does:
1. `ctx = get_current_context()`
2. Walk `c = ctx.parent`, then `c.parent`, and so on until `None`. The current context itself is **not** searched.
3. At each ancestor, if `name in c.params`, take `c.params[name]` as the value and stop. The nearest ancestor wins.
4. If nothing was found and `default` is not the sentinel, use `default`.
5. If nothing was found and there is no default: `raise RuntimeError(f"No ancestor context has parameter '{name}'.")`
6. `return ctx.invoke(f, value, *args, **kwargs)`

The value is injected as the first positional argument.

## 2. Normal behaviour

```python
@click.group()
@click.option("--verbose", is_flag=True)
def cli(verbose): pass

@cli.command()
@click.pass_ancestor_param("verbose")
def sub(verbose):
    click.echo(f"v={verbose}")
```
`cli --verbose sub` prints `v=True`. `cli sub` prints `v=False`.

```python
@cli.command()
@click.pass_parent_context
def sub2(parent):
    click.echo(parent.command.name + ":" + str(parent.params["verbose"]))
```
`cli --verbose sub2` prints `cli:True`. Here `cli` is the command name, which is the function name.

Nested groups three levels deep (`root` > `mid` > `leaf`):
- `pass_parent_context` in `leaf` gives the `mid` context.
- `pass_ancestor_param("x")` searches `mid`, then `root`.
- If both `mid` and `root` define `x`, the value from `mid` wins.
- If only `root` defines `x`, its value is used.

Stacking with `@click.option` works in either order relative to the decorator, as with `pass_obj`. The injected value comes first, then the option values as keyword arguments. Example: `def sub(verbose, count)`.

The wrapper keeps `f.__name__` and `f.__doc__`.

## 3. Errors

Both errors are plain `RuntimeError`, with these exact messages:
- `Context has no parent.`
- `No ancestor context has parameter 'verbose'.` The `name` is inserted with plain quotes, not `repr`.

The errors are not converted to usage errors. When run through `CliRunner.invoke`, `result.exception` is the `RuntimeError` and `result.exit_code == 1`. When the wrapper is called directly inside `with ctx:`, the `RuntimeError` propagates.

## 4. Edge cases

- In a root command, `pass_parent_context` raises `RuntimeError("Context has no parent.")`. `pass_ancestor_param(..., default=5)` yields 5, and without a default it raises the error above.
- `default=None` is honored: `None` is injected and no error is raised.
- A found value is never replaced by the default, even if the value is `None` or falsy. `params[name] = None` counts as found.
- A parameter with `expose_value=False` is never stored in `ctx.params`, so it is not found. This means the default is used, or the error is raised.
- Names are matched case-sensitively and exactly against `ctx.params` keys, which are the Python parameter names (`--dry-run` has the key `dry_run`).
- An empty string name never matches, so the default or the error applies. No validation is performed.
- Both decorators work with `multiple=True` options, envvars and defaults, because they read `ctx.params` as populated. A group's params are already resolved when the subcommand runs.
- The decorators add no parameters, so help output, shell completion and `to_info_dict` are unaffected.
- The decorators use `ctx.invoke`, so they work when stacked with `pass_context` or `pass_obj` in the same way as `make_pass_decorator`.

## 5. Non-goals

- No searching of `ctx.meta`, `ctx.obj` or `default_map`.
- No searching of the current context's own params.
- No type checking or validation of `name`.
- No support for dotted names, multiple names, or callable defaults.
- No bare-form `@click.pass_ancestor_param`.
- No changes to `Context`.

## 6. Backwards compatibility

No existing function, decorator, `to_info_dict()` result, help text, repr or error message changes. Only the two new names are added to `click.__all__`-style re-exports.

## 7. Documentation and changelog

- Add a short subsection to `docs/commands-and-groups.md` under Context Object, describing both decorators with an example. Use a `python` code block, not an executable eval-rst block.
- Add a `CHANGES.md` entry at the top of the current unreleased section, for example: ``Add {func}`pass_parent_context` and {func}`pass_ancestor_param` decorators.``