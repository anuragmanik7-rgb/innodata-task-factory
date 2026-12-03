Add Context.call_on_error, Context.call_on_success and Context.exit_exception

When a command acquires something that needs finishing differently depending on how the command ended (for example, committing a transaction on success and rolling it back on failure, or reporting a failure to a log), the only tool today is `Context.call_on_close`. That callback gets no information about whether the command succeeded. This request adds two kinds of teardown hooks to `click.Context`, one that runs only when the context ends with an error and one that runs only when it ends successfully, plus an attribute that exposes the ending exception.

## Requirements

### New public names

All three are members of `click.core.Context` (already exported as `click.Context`). Nothing new is exported from `click/__init__.py`, and `Context.__init__` gets no new parameters.

- `Context.exit_exception`: an instance attribute, initialised to `None` in `__init__`. Type: `BaseException | None`.
- `Context.call_on_error(self, f)`: registers `f` as an error hook. When run, it is called as `f(exc)` with exactly one positional argument, the exception instance.
- `Context.call_on_success(self, f)`: registers `f` as a success hook. When run, it is called as `f()` with no arguments.

Both methods take the parameter `f` (positional-or-keyword), use the existing `F` TypeVar for typing, and return `f` itself (the identical object) so they work as decorators:

```python
@ctx.call_on_error
def report(exc): ...

@ctx.call_on_success
def commit(): ...
```

Registration does no validation. A non-callable is accepted at registration and fails with the normal `TypeError` when it is called. Registering the same function twice registers it twice, so it runs twice.

### When hooks run

Hooks run at context teardown, the same moment `call_on_close` callbacks and `with_resource` managers are unwound:

- when `Context.__exit__` brings the nesting depth to 0 (this includes `with ctx:` and `with ctx.scope():`, i.e. `scope(cleanup=True)`),
- when `Context.close()` is called explicitly,
- when `Context.exit(code)` is called.

Hooks run before all regular close callbacks and resources. A `call_on_close` callback registered before or after a hook still runs after all hooks. Regular callbacks keep their existing behaviour and order.

### Success versus error

At the start of teardown the context determines the ending exception:

- Teardown via `__exit__` with a non-None exception value: that exception. This covers any `BaseException` (ordinary exceptions, `UsageError` and other `ClickException`s, `Abort`, `Exit`, `KeyboardInterrupt`, `EOFError`).
- Exception to the above: an `Exit` instance whose `exit_code == 0` counts as no exception, i.e. success.
- Teardown via `__exit__` with no exception: none.
- An explicit `Context.close()`: none, so it is a success.

With no ending exception, only success hooks run. Otherwise only error hooks run, each receiving the ending exception (the very same object, `is` identity). The other kind never runs.

Within one kind, hooks run in reverse registration order (last registered first).

Classification is based on the exception entering the final `__exit__`, and happens before the exit stack unwinds. A `with_resource` manager that would suppress the exception therefore does not change the classification (error hooks still run).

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

If the callback instead raises `click.UsageError("x")` or `RuntimeError("boom")`, then `log == ["err", "close"]` (with the hook receiving that exact exception), and exit codes are unchanged (2 for `UsageError`, 1 for the `RuntimeError`).

### Context.exit(code)

`Context.exit(code=0)` currently closes the context and then raises `Exit(code)`. New behaviour, in this order:

1. Create the `Exit(code)` instance.
2. Tear down the context, using that `Exit` instance as the ending exception for hook classification (code 0 is success, nonzero is error; error hooks receive that instance).
3. Raise the same `Exit` instance.

The exit stack (`call_on_close` / `with_resource`) still receives no exception info on this path, as today. Hooks are consumed by this teardown, so the later `__exit__` at depth 0 does not run them again. Thus `ctx.exit(1)` in a command callback calls error hooks once with an `Exit` whose `exit_code == 1`; `ctx.exit()` or `ctx.exit(0)` runs success hooks once. Exit codes of the process are unchanged (`ctx.exit(4)` still exits with 4). `ctx.abort()` raises `Abort`, which is an error: error hooks get the `Abort` instance and the output is still "Aborted!" with exit code 1.

### exit_exception

- It is `None` on a fresh context and whenever the context is not tearing down.
- During teardown, after classification and until teardown finishes, it is the ending exception for an error and stays `None` for success. This applies to the hooks and to the regular close callbacks and resources run afterwards.
- When teardown finishes, normally or via an exception from a hook, it is reset to `None`.
- An `Exit` with code 0 leaves it `None`.

### Hooks raising

- An exception raised by a hook propagates out of the teardown call (`__exit__`, `close`, `exit`). This includes the `TypeError` from a hook with the wrong arity (e.g. a zero-argument function given to `call_on_error`, or a function requiring arguments given to `call_on_success`).
- Remaining unrun hooks of that teardown are skipped.
- Regular close callbacks and resources are still unwound; their exit stack `__exit__` still receives the original exception info as before.
- The hook's exception is what propagates. The exit stack's return value must not suppress it, even if a resource such as `contextlib.suppress(Exception)` is registered.

### Nested contexts and depth

- Each context owns its hooks. A subcommand context tears down when its `with sub_ctx:` exits, so its hooks run before the parent's. If the subcommand callback raises, both contexts see that exception as their ending exception: the child's error hooks run first, then the parent's.
- Hooks run only when depth reaches 0. With `with ctx: with ctx:` the inner exit runs nothing. If an exception is caught between the inner and outer `with` so the outer exits cleanly, the outer is a success.
- `with ctx.scope(cleanup=False):` runs no hooks of either kind, even if an exception escapes. Hooks stay registered and run at the next real teardown (for example a later `ctx.close()`).
- For chained groups, each subcommand context tears down at its own `with`. If the second raises, the first's success hooks have already run and the second's error hooks run.
- For a group with a succeeding subcommand, the group's context tears down after the subcommand's and after the result callback; success hooks run for both (child first).
- `ctx.invoke(other_command)` creates a sub-context following the same rules.

### Reuse

Teardown consumes the registered hooks: afterwards the hook lists are empty, so a second `close()` runs nothing. Hooks registered during a teardown (from inside a hook) are kept for the next teardown and do not run in the current one.

### Unchanged behaviour

- With no hooks registered, behaviour is identical to today.
- Parse errors in `make_context` (which parses inside `scope(cleanup=False)` and never closes the context on failure) do not run hooks. Leave as is.
- No new messages, exception types or exit codes. `to_info_dict`, help, completion, and parameter handling are unaffected and do not mention hooks.
- An exception from a hook shows up as `result.exception` in `CliRunner.invoke`.
- `close()` still passes `None` exception info to the exit stack. If you extend the internal `_close_with_exception_info`, keep its existing three-parameter call shape and return value (the exit stack's `__exit__` result); any new parameter must be optional.

## Documentation

- Each new method gets a docstring containing `.. versionadded:: 8.6.0`.
- Add a short paragraph in `docs/api.md` under the Context section pointing at `Context.call_on_error`, `Context.call_on_success` and `Context.exit_exception`.
- Add a new top section `## Version 8.6.0` in `CHANGES.md` marked `Unreleased`, with one bullet describing the feature.

## Constraints

- Do not modify or delete existing tests; all must keep passing.
- Keep the change focused on the above. Non-goals: no priority/ordering parameter, no unregistering API, no "always" hook kind, no hooks that suppress exceptions, no hooks on `Command`/`Group`/`Parameter`, no async support, no changes to `Exit`/`Abort` or other exception classes.
- Follow project style: type annotations, docstrings, `from __future__ import annotations`.
