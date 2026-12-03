# Contract: `pass_parent_context` and `pass_ancestor_param`

## 1. New public names

Both are defined in `src/click/decorators.py` and re-exported in `src/click/__init__.py` as `from .decorators import pass_parent_context as pass_parent_context` and `from .decorators import pass_ancestor_param as pass_ancestor_param`. Both are available as `click.pass_parent_context` and `click.pass_ancestor_param`.

### `click.pass_parent_context`
```python
def pass_parent_context(f: Callable[Concatenate[Context, P], R]) -> Callable[P, R]
```
- Used bare, with no parentheses: `@click.pass_parent_context`.
- The wrapper calls `ctx = get_current_context()`, then `parent = ctx.parent`.
- If `parent is None`, it raises `RuntimeError("Context has no parent.")`. The callback is NOT called.
- Otherwise it returns `f(parent, *args, **kwargs)`. The parent is the first positional argument. Calling it directly, not through `ctx.invoke`, is fine.
- It applies `functools.update_wrapper(new_func, f)`, so `__name__`, `__doc__` and `__wrapped__` are preserved.

### `click.pass_ancestor_param`
```python
def pass_ancestor_param(name: str, *, default: Any = UNSET) -> Callable[[Callable[Concatenate[Any, P], R]], Callable[P, R]]
```
- `name` is the only positional parameter. `default` is keyword-only.
- `UNSET` is a new private module-level sentinel in `decorators.py`, named `_UNSET`, created with `object()`. Do not use any other existing click sentinel. Public use should not pass it explicitly. Absence of `default` means "no default".
- Used with parentheses: `@click.pass_ancestor_param("verbose")`.
- The wrapper starts at `ctx = get_current_context()`, then `cur = ctx.parent`, and walks upward through `cur.parent`. The current context itself is NOT searched.
- At each ancestor it checks `name in cur.params`. The first ancestor that contains the key wins (nearest wins), and its value is `cur.params[name]`. The value may be `None`, `False`, `0` or `""`, and it is still found.
- The value is passed as the first positional argument: `f(value, *args, **kwargs)`.
- If no ancestor has the key:
  - If `default` was supplied, including `default=None`, pass `default`. The check is `default is not _UNSET`.
  - Otherwise raise `RuntimeError(f"No ancestor context has parameter '{name}'.")`. Example: `No ancestor context has parameter 'verbose'.`
- `ctx.params` only contains parameters with `expose_value=True`, so an `expose_value=False` parameter is not found. It follows the same not-found rules above.
- `update_wrapper` is applied.

## 2. Normal behaviour examples
```python
@click.group()
@click.option('--verbose', is_flag=True)
def cli(verbose): pass

@cli.command()
@click.pass_parent_context
def sub(parent):
    click.echo(type(parent).__name__)          # Context
    click.echo(parent.params['verbose'])
```
`cli sub` (via CliRunner) prints `Context`, then `False`. With `--verbose sub` the second line is `True`.

```python
@cli.command()
@click.pass_ancestor_param('verbose')
def sub2(v): click.echo(v)
```
`--verbose sub2` prints `True`.

Three levels: root has `--level` with value `a`, mid has `--level` with value `b`, and a leaf uses `pass_ancestor_param('level')`. The leaf receives `b` (nearest wins). If only the root defines the parameter, the leaf receives the root's value.

Stacking: the decorators work together with `@click.option` and `@click.argument` on the same command. Injected value comes first, then the normal parameters as keyword arguments:
```python
@cli.command()
@click.option('--n', type=int)
@click.pass_ancestor_param('verbose')
def sub3(v, n): ...
```

## 3. Errors
- Both errors are `RuntimeError`, with exactly these messages:
  - `Context has no parent.`
  - `No ancestor context has parameter '<name>'.`
- They are not converted to `UsageError`. Under `CliRunner.invoke` they surface as `result.exception` (a `RuntimeError`) with `result.exit_code == 1`.
- Called outside any context, `get_current_context()` raises its usual `RuntimeError("There is no active click context.")`, unchanged.

## 4. Edge cases
- Root command (no parent) with `pass_parent_context`: raises `Context has no parent.`
- Root command with `pass_ancestor_param('x')`: no ancestors, so use `default` if given, else raise the error above.
- `default=None` is honored: the callback receives `None`.
- A default is used only when the name is absent from every ancestor. If an ancestor has the key with value `None`, that `None` wins over the default.
- Name matching is case-sensitive and uses the parameter's Python name (the key in `ctx.params`, e.g. `dry_run` for `--dry-run`).
- The current command's own parameters are not considered.
- Envvars, defaults, `required` and `multiple` need no special handling. Whatever value is in `params` is passed as-is (a tuple for `multiple`).
- Help output, shell completion and `to_info_dict` are not affected, since the decorators add no parameters.
- During resilient parsing (e.g. completion) the callback is not run, so nothing special is needed.
- The decorators may be applied before or after `@click.command()`/`@cli.command()` in the usual way, i.e. below it, like `pass_context`.

## 5. Non-goals
- No searching of the current context.
- No `ctx.meta` or `ctx.obj` lookup.
- No dotted names and no multiple names.
- No new `Context` methods.
- No deprecation or warnings.
- No bare-use form for `pass_ancestor_param`, and no parenthesised form for `pass_parent_context`.

## 6. Backwards compatibility
All existing decorators, signatures and behaviour (`pass_context`, `pass_obj`, `make_pass_decorator`, `pass_meta_key`) are unchanged. The only addition to existing files is the new exports, the private sentinel, docs and changelog.

## Docs and changelog
- Add a short subsection to `docs/commands-and-groups.md` (under Context Object) showing both decorators.
- Add a `CHANGES.md` bullet under the top version: `Add {func}`pass_parent_context` and {func}`pass_ancestor_param` decorators ...`.
