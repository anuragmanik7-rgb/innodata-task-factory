# Let commands map uncaught exceptions to an exit code and an error message

I write command line tools with click where the callbacks call into my own library code. That code raises ordinary exceptions such as `FileNotFoundError` or `ValueError`. Today, any exception that is not a `ClickException` escapes `main()` as a traceback. To get a clean `Error: ...` line and a specific exit code, I have to wrap every callback in try/except and call `sys.exit` or raise `ClickException` myself. That is repetitive, and it is easy to forget in one subcommand.

I would like `click.Command` to accept a new keyword argument `error_map` (default `None`). It maps exception classes to `(exit_code, message)` tuples. `message` is a `str` or `None`. `Group`, `CommandCollection`, `@click.command(...)`, `@click.group(...)`, `Group.command(...)` and `Group.group(...)` should all forward it. The entries are also available as the plain dict attribute `Command.error_handlers` (a copy, `{}` when unset). There should also be a method `Command.error_handlers_for(ctx)` that returns a new dict with the registry that applies to a failure in that command: its own if non-empty, otherwise that of the nearest parent command on the context chain with a non-empty one, otherwise `{}`. Registries are never merged.

When a command run through `main()` in standalone mode fails with a mapped exception, click should print `Error: <text>` to stderr and exit with the given code. If `message` is `None`, the text is `str(exc)`. Otherwise it is `message` with every literal `{exc}` replaced by `str(exc)` (plain replacement, not `str.format`). The most specific match in the exception's MRO wins, regardless of the order of the mapping.

```python
@click.command(error_map={
    FileNotFoundError: (3, None),
    ValueError: (4, "bad value ({exc})"),
})
def cli():
    raise ValueError("nope")
```

Running this prints `Error: bad value (nope)` to stderr and exits with status 4.

Details:
- Validation happens in the constructor and raises `TypeError`: keys must be exception classes, values must be 2-tuples, the code must be an int (not a bool), and the message must be a `str` or `None`.
- The failing command is the innermost one being processed, including its parameter callbacks, and a group's own callback and result callback count as the group. A subcommand's registry never applies to its group's failures. A group's registry applies to a subcommand only if the subcommand's own registry and those between them are empty.
- Only `Exception` instances that click does not already handle are consulted. `ClickException`, `Abort`, `Exit`, `KeyboardInterrupt`, `EOFError` and EPIPE `OSError` keep their current behaviour even if mapped.
- Unmapped exceptions propagate unchanged. With `standalone_mode=False` the original exception is re-raised and nothing is printed.
- Context cleanups (`with_resource`, `call_on_close`) run before the message is written.
- Commands without `error_map` behave exactly as before, and info dicts, `repr()` and help output do not change.
