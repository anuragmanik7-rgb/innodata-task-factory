# Add assertion helpers to `click.testing.Result`

## Motivation

Tests written with `CliRunner` repeat the same boilerplate: `assert result.exit_code == 0`, `assert "text" in result.output`, and so on. When one of these fails, pytest shows only the bare comparison. The output of the command and the exception that was swallowed by the runner are not shown, so the author has to add prints or rerun under a debugger to see what went wrong.

## Proposal

Add four methods to `click.testing.Result`. Each returns the same `Result` object on success, so calls can be chained. When one fails, it raises an `AssertionError` whose message includes the exit code, the captured exception and the command output.

```python
Result.assert_success() -> Result
Result.assert_exit_code(code: int) -> Result
Result.assert_output_contains(text: str, stream: str = "output") -> Result
Result.assert_failed_with(exception_type) -> Result   # a type, or a tuple of types
```

Parameters can be passed positionally or by the keyword names above. There are no new module-level names and no changes to `CliRunner`.

```python
result = runner.invoke(cli, ["--name", "x"])
result.assert_success().assert_output_contains("Hello x").assert_output_contains("", stream="stderr")
```

## Behaviour

- `assert_success()` passes only if the exit code is 0. `assert_exit_code(code)` passes only if the exit code equals `code` exactly.
- `assert_output_contains(text, stream)` passes if `text` is a substring of the chosen stream's text. `"output"` is the mixed stdout and stderr (`result.output`), `"stdout"` is `result.stdout` and `"stderr"` is `result.stderr`. The match is case-sensitive, and the empty string always matches. Normal decoded text is used, so `\r\n` is already seen as `\n`.
- Any other `stream` value raises `ValueError` with the message `Invalid stream 'foo'. Choose from 'output', 'stdout' or 'stderr'.` (the value is shown with `repr`). This is checked before the substring check, so it is raised even if the text would have been found and whatever the exit code.
- `assert_failed_with(exception_type)` passes only if the runner caught an exception (`result.exception`) that is an instance of `exception_type`. A tuple of types is accepted, with `isinstance` semantics. A `SystemExit` never counts as a failure here, even when `SystemExit` is the requested type. So `sys.exit(2)`, a nonzero `click.exceptions.Exit` and usage errors are all treated as "no exception". Arguments that `isinstance` rejects raise its `TypeError`.
- Assertion failures raise the built-in `AssertionError`. The message is a headline line followed by these lines, in this order:

```
exit code: <N>
exception: <repr(result.exception)>
output:
<result.output>
```

  `<N>` is the exit code. The exception line reads `exception: None` when there is none. The full mixed `result.output` always follows the `output:` line, whichever stream was checked, appended verbatim with nothing added after it.
- Headlines:
  - `assert_success`: `Expected exit code 0, got <N>.`
  - `assert_exit_code`: `Expected exit code <code>, got <N>.`
  - `assert_output_contains`: `Expected <stream> to contain <text!r>.`, for example `Expected stderr to contain 'boom'.`
  - `assert_failed_with` with no exception, or with a `SystemExit`: `Expected an exception of type <name>, but none was raised.`
  - `assert_failed_with` with a different exception: `Expected an exception of type <name>, got <type(exception).__name__>.`

  `<name>` is the `__name__` of the given type. For a tuple, the names are joined with `" or "`, for example `ValueError or KeyError`.
- In a chain, the first failing assertion raises and stops the rest. The methods do not modify the result.
- Example: a command that calls `sys.exit(3)` passes `assert_exit_code(3)` but fails `assert_failed_with(SystemExit)`. A command that raises `ValueError` has exit code 1 and passes `assert_exit_code(1)`, `assert_failed_with(ValueError)` and `assert_failed_with(Exception)`. `assert_success()` on it fails, and its message contains `exception: ValueError(...)`.

## Compatibility

Code that does not use these methods behaves exactly as before. This includes `Result` attributes, `repr` and `CliRunner.invoke`. Existing tests must keep passing.
