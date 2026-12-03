# Contract: `Context.call_on_error`, `Context.call_on_success`, `Context.exit_exception`

## 1. New public names

All are members of `click.core.Context`, which is already exported as `click.Context`. No change to `src/click/__init__.py`.

```python
class Context:
    exit_exception: BaseException | None   # instance attribute, initialised to None in __init__

    def call_on_error(self, f: F) -> F: ...
    def call_on_success(self, f: F) -> F: ...
```

`F` is the existing `TypeVar("F", bound="t.Callable[..., t.Any]")` in `core.py`. The parameter is named `f` and is positional-or-keyword.

- `call_on_error(f)` registers `f` as an *error hook*. `f` is called as `f(exc)` with exactly one positional argument, the exception instance.
- `call_on_success(f)` registers `f` as a *success hook*. `f` is called as `f()` with no arguments.
- Both return `f` itself (the identical object), so they work as decorators:

```python
@ctx.call_on_error
def report(exc): ...

@ctx.call_on_success
def commit(): ...
```

- Registration performs no validation. A non-callable is accepted at registration and fails with the normal `TypeError` when it is called. Do not add checks.
- Registering the same function twice registers it twice, so it runs twice.
- The registration return value is not used for anything else. Nothing is added to `Context.__init__` parameters.

## 2. Behaviour

### 2.1 When hooks run

Hooks run when the context is torn down, at the same moment `call_on_close` callbacks and `with_resource` managers are unwound. That moment is:

- when `Context.__exit__` brings the nesting depth to 0. This includes `with ctx:` and `with ctx.scope():`, i.e. `scope(cleanup=True)`.
- when `Context.close()` is called explicitly.
- when `Context.exit(code)` is called (see 2.3).

Hooks run **before** all regular close callbacks and resources (`call_on_close`, `with_resource`). Regular callbacks keep their existing behaviour and order.

### 2.2 Success versus error classification

When teardown begins, the context computes the *ending exception*:

- A teardown through `__exit__` with `exc_value is not None` has ending exception `exc_value`. This covers any `BaseException`: ordinary exceptions, `ClickException` subclasses such as `UsageError`, `Abort`, `Exit`, `KeyboardInterrupt`.
- **Exception:** an `Exit` instance with `exit_code == 0` counts as **no exception**, i.e. success.
- A teardown through `__exit__` with no exception has no ending exception.
- An explicit `Context.close()` has no ending exception, so it is a success.

If there is no ending exception, only success hooks run. Otherwise only error hooks run, each receiving the ending exception. The other kind never runs.

Ordering within one kind is **reverse registration order**, last registered runs first. Error and success hooks are tracked separately, so ordering between the two kinds never matters because only one kind runs.

Classification is based on the exception entering the context's final `__exit__`, not on the final outcome of the program. Hooks run before the exit stack unwinds, so a `with_resource` manager that would suppress the exception does not change the classification.

Example:

```python
log = []

@click.command()
@click.pass_context
def cli(ctx):
    ctx.call_on_close(lambda: log.append("close"))
    ctx.call_on_success(lambda: log.append("ok1"))
    ctx.call_on_success(lambda: log.append("ok2"))
    ctx.call_on_error(lambda e: log.append("err"))

CliRunner().invoke(cli, [])
assert log == ["ok2", "ok1", "close"]
```

If the callback instead does `raise click.UsageError("x")` or `raise RuntimeError("boom")`, then `log == ["err", "close"]` and the hook received that very exception instance (`is` identity).

### 2.3 `Context.exit(code)`

`Context.exit(code=0)` currently calls `self.close()` and then raises `Exit(code)`. New behaviour:

1. Create the `Exit(code)` instance first.
2. Tear down the context. Hooks are classified with that `Exit` instance as the ending exception, so code 0 gives success and a nonzero code gives error. The error hooks receive that instance.
3. Raise the same `Exit` instance.

The exit stack (`call_on_close` / `with_resource`) still receives no exception info on this path, exactly as today. The later `__exit__` at depth 0 finds nothing left to run: the hooks were consumed, so they do not run a second time.

So `ctx.exit(1)` inside a command callback results in the error hooks being called once with an `Exit` whose `exit_code == 1`. `ctx.exit(0)`, or `ctx.exit()`, results in the success hooks running once.

`Command.main()` in standalone mode ends a normal run with `ctx.exit()`, so success hooks run there. In non-standalone mode a normal `return rv` leaves the `with`, which is also success.

### 2.4 `exit_exception`

- `ctx.exit_exception` is `None` on a fresh context and whenever the context is not tearing down.
- During teardown, once classification is done and until teardown finishes, it is set to the ending exception for an error and stays `None` for success. This covers the hooks **and** the regular close callbacks and resources that run afterwards.
- When teardown finishes, whether normally or by an exception from a hook, it is reset to `None`.
- An `Exit` with code 0 leaves it `None`.

### 2.5 Hooks raising

- An exception raised inside a hook propagates out of the teardown call (`__exit__`, `close`, `exit`).
- Remaining unrun hooks of that teardown are skipped.
- The regular close callbacks and resources are still unwound (try/finally behaviour). Their `ExitStack.__exit__` still receives the original exception info as before.
- In the propagating case the hook's exception is what propagates. The exit stack's return value is not used to suppress it.

### 2.6 Nested contexts

Each context owns its hooks. A subcommand context entered with `with sub_ctx:` tears down when that `with` exits, so its hooks run before the parent's.

An exception raised in the subcommand callback propagates, and both contexts see it as their ending exception. The child's error hooks run first, then the parent's.

### 2.7 Nesting depth and `scope(cleanup=False)`

- Hooks only run when the depth reaches 0, like `call_on_close`. With `with ctx: with ctx:` the inner exit runs nothing.
- If an exception is caught between the inner and outer `with` so the outer exits cleanly, the outer sees success.
- `with ctx.scope(cleanup=False):` runs no hooks of either kind, even if an exception escapes it. Hooks stay registered and run at the next real teardown.

### 2.8 Reuse

A teardown consumes the registered hooks. After teardown the hook lists are empty, matching the fresh `ExitStack` the code already creates. Hooks registered *during* a teardown, from inside a hook, are kept for the next teardown and do not run in the current one.

## 3. Messages and exceptions

This feature adds **no** new error or usage messages, no new exception types, and no new exit codes. Exit codes and output of existing exceptions are unchanged:

- `UsageError` gives exit code 2.
- `Abort` gives "Aborted!" and exit code 1.
- `Exit(n)` gives exit code `n`.

Hook exceptions follow 2.5 and are not converted. In `CliRunner.invoke`, an exception raised by a hook shows up as `result.exception`, as for any callback exception.

## 4. Edge cases

- **No hooks registered:** behaviour is identical to today.
- **Errors during parsing:** `make_context` parses inside `scope(cleanup=False)` and the context is never closed if parsing fails (missing argument, bad option). Hooks registered by parameter callbacks therefore do not run in that case. This is unchanged and not a bug to fix.
- **`ctx.abort()`:** raises `Abort`, an error. Error hooks get the `Abort` instance.
- **`KeyboardInterrupt` / `EOFError` escaping the callback:** an error. Hooks get that instance.
- **Hooks and `call_on_close`:** hooks always precede close callbacks and resources. A `call_on_close` callback registered before or after a hook still runs after all hooks.
- **Chained groups:** each subcommand context tears down at its own `with sub_ctx:` in the loop. If the second subcommand raises, the first subcommand's success hooks have already run, and the second's error hooks run on the exception.
- **Group with a subcommand that succeeds:** the group's context tears down after the subcommand's and after the result callback. Success hooks run for both.
- **`ctx.invoke(other_command)`:** creates a sub-context entered with `with ... ctx`. Its hooks follow the same rules.
- **Envvars, defaults, `required`, `multiple`, help output, shell completion, `to_info_dict`:** not affected. `to_info_dict` output does not include hooks or `exit_exception`. Shell completion creates contexts with `resilient_parsing` that are not closed through the normal path, and nothing special is added.
- **Case sensitivity, empty input:** not applicable.
- **Argument checking:** `f` of `call_on_error` is called with exactly one positional argument. A zero-argument function registered there raises `TypeError` when called, which propagates per 2.5. Same for a function that needs arguments registered with `call_on_success`.

## 5. Non-goals

- No priority or ordering parameter.
- No removal or unregistering API.
- No new hook kind such as "always".
- No change to what the exit stack, `call_on_close` or `with_resource` receive or how they order.
- No suppression of the exception by a hook.
- No new `Context.__init__` parameters.
- No hooks on `Command`, `Group` or `Parameter`.
- No async support.
- No change to `Exit`, `Abort` or exception classes.
- No exposure of hooks in `to_info_dict`.
- No export from `click/__init__.py`.

## 6. Backwards compatibility

- `call_on_close`, `with_resource`, `close()`, `scope()`, `__enter__` and `__exit__` behave exactly as before when no hooks are registered.
- `Context.exit` keeps its signature, still closes before raising `Exit(code)`, and the raised `Exit` has the same `exit_code`.
- `close()` still passes `None` exception info to the exit stack.
- `_close_with_exception_info` keeps its three-parameter call shape and its return value (the exit stack's `__exit__` result). Any extra parameter added to it must be optional.
- Existing tests in `tests/` must pass unchanged.

## 7. Documentation

- Each new method gets a docstring with `.. versionadded:: 8.6.0`.
- Add a short paragraph in `docs/api.md` under the Context section, pointing at `Context.call_on_error`, `Context.call_on_success` and `Context.exit_exception`, which are autodocumented via `:members:`.
- `CHANGES.md` gets a new top section `## Version 8.6.0` with `Unreleased` and one bullet describing the feature.