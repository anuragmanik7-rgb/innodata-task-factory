# Contract: `Result` assertion helpers (`click.testing`)

## 1. New public names

Four new methods on `click.testing.Result`. No new module-level names, no new exports in `click/__init__.py`, and no changes to `CliRunner`.

```python
Result.assert_success(self) -> Result
Result.assert_exit_code(self, code: int) -> Result
Result.assert_output_contains(self, text: str, stream: str = "output") -> Result
Result.assert_failed_with(self, exception_type: type[BaseException] | tuple[type[BaseException], ...]) -> Result
```

Every method returns the same `Result` object (`self`) on success, so calls can be chained. Parameters may be passed positionally or by keyword, using the names above.

## 2. Normal behaviour

- `assert_success()` passes iff `result.exit_code == 0`.
- `assert_exit_code(code)` passes iff `result.exit_code == code` (exact equality, no truncation or coercion).
- `assert_output_contains(text, stream="output")` passes iff `text` is a substring of the chosen stream's text:
  - `"output"` checks `result.output` (mixed stdout and stderr).
  - `"stdout"` checks `result.stdout`.
  - `"stderr"` checks `result.stderr`.
  - The check is case-sensitive. The empty string `""` is always contained, so it passes.
  - The existing decoded properties are used, so `\r\n` is already normalised to `\n`.
- `assert_failed_with(exception_type)` passes iff `result.exception` is not `None` and `isinstance(result.exception, exception_type)`. A tuple of types is accepted, with `isinstance` semantics.
  - `SystemExit` never counts as a failure for this method. If `result.exception` is a `SystemExit` instance (for example from `sys.exit(2)`, a `click.exceptions.Exit` with a nonzero code, or an usage error), it is treated as "no exception", even if `exception_type` is `SystemExit`. The assertion then fails with the "no exception" message below.
  - `ClickException` subclasses such as `UsageError` do not appear as `result.exception` because Click turns them into `SystemExit`. Only real exceptions caught by the runner count.

Example:
```python
result = runner.invoke(cli, ["--name", "x"])
result.assert_success().assert_output_contains("Hello x").assert_output_contains("", stream="stderr")
```

## 3. Failure behaviour and messages

All assertion failures raise `AssertionError` (built-in). Nothing is printed and no exit code is involved.

Invalid `stream` (anything other than exactly `"output"`, `"stdout"`, `"stderr"`) raises `ValueError` with the exact message:

`Invalid stream 'foo'. Choose from 'output', 'stdout' or 'stderr'.`

(where `'foo'` is `repr(stream)`). The stream is validated before the substring check, so an invalid stream raises `ValueError` even if the text would be present, and it raises regardless of exit code.

Every `AssertionError` message has this layout: a first line describing the failed expectation (the "headline"), then exactly these diagnostic lines, in order:

```
<headline>
exit code: <N>
exception: <repr(result.exception)>
output:
<result.output>
```

- `<N>` is `result.exit_code`, formatted as in `f"exit code: {N}"`.
- `<repr(result.exception)>` is `repr(result.exception)`, which is `None` when there is no exception, giving the line `exception: None`.
- The line `output:` is followed by a newline and then the full `result.output` (mixed stream), regardless of which stream was being checked. The output is appended verbatim with no trailing text added.

Headlines (exact):
- `assert_success`: `Expected exit code 0, got <N>.`
- `assert_exit_code`: `Expected exit code <code>, got <N>.`
- `assert_output_contains`: `Expected <stream> to contain <text!r>.` e.g. `Expected stderr to contain 'boom'.`
- `assert_failed_with` when there is no exception, or the exception is a `SystemExit`: `Expected an exception of type <name>, but none was raised.`
- `assert_failed_with` when a different exception exists: `Expected an exception of type <name>, got <type(exception).__name__>.`

`<name>` is the `__name__` of `exception_type`, or for a tuple the `__name__`s joined with `" or "` (e.g. `ValueError or KeyError`).

## 4. Edge cases

- Repeated or chained use works; the first failing assertion raises and stops the chain.
- A `Result` with a nonzero exit code produced by `sys.exit(3)` has a `SystemExit` as `result.exception`; `assert_exit_code(3)` passes, `assert_failed_with(SystemExit)` fails.
- A command that raised `ValueError` has `exit_code == 1`; `assert_exit_code(1)` and `assert_failed_with(ValueError)` and `assert_failed_with(Exception)` pass; `assert_success` fails with `exception: ValueError(...)` in the message.
- Assertion methods do not modify the result or any attribute.
- `assert_failed_with` does not validate that `exception_type` is a type; invalid arguments follow `isinstance` behaviour (`TypeError`).

## 5. Non-goals

- No regex, equality, or negative ("not contains") assertions.
- No assertions on `return_value`, `exc_info`, or exception messages.
- No changes to `CliRunner.invoke`, to `Result.__repr__`, or to how exit codes are computed.
- No pytest plugin, fixtures, or new dependencies.

## 6. Backwards compatibility

All existing `Result` attributes, `repr`, properties and `CliRunner` behaviour are unchanged. Only the four new methods are added.