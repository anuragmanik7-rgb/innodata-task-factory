# Contract: bounded retries for `click.prompt` and `Option` prompts

## 1. New public surface

No new module, class, exception or decorator is added. Nothing is added to `src/click/__init__.py`, and no new exception type is introduced.

### 1.1 `click.prompt` / `click.termui.prompt`

A new **keyword-only** parameter is added at the end of the signature, in both `@t.overload` stubs and in the implementation:

```python
def prompt(
    text: str,
    default=None,
    hide_input: bool = False,
    confirmation_prompt: bool | str = False,
    type=None,
    value_proc=None,
    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
    *,
    max_attempts: int | None = None,
) -> V
```

All existing parameters keep their positions, names and defaults. The return type is unchanged. The docstring gets a `:param max_attempts:` entry and `.. versionadded:: 8.6.0`.

### 1.2 `click.Option` / `click.core.Option`

- New constructor keyword `prompt_max_attempts: int | None = None`. It is an explicit keyword placed after `deprecated` and before `**attrs`, so existing positional order is unaffected. `@click.option(..., prompt_max_attempts=N)` works via `**attrs` forwarding with no decorator change.
- New instance attribute `Option.prompt_max_attempts: int | None`, set to the constructor value. The class-level annotation is added next to `prompt_required`. The docstring gets a `:param prompt_max_attempts:` entry and `.. versionadded:: 8.6.0`.
- `Option.to_info_dict()` gains the key `"prompt_max_attempts"` whose value is `self.prompt_max_attempts`. It is always present, `None` by default. The key is emitted for every `Option`, including the automatic help option and other built-in options, whether or not prompting is enabled.

## 2. Semantics

### 2.1 What counts as an invalid answer (an "attempt")

A per-call counter starts at 0 on every call to `prompt()`. It is incremented by one for each of the following:

1. `value_proc(value)` raises `UsageError` or any subclass, including `BadParameter` and `MissingParameter`. This also covers the `convert_type`-derived value_proc and `Option.prompt_for_value`'s `process_value` lambda.
2. The confirmation answer does not equal the first answer, when `confirmation_prompt` is set.

Both kinds share one counter.

The following do **not** count:

- Empty input when there is no default. The prompt is simply repeated.
- A confirmation re-read where `value2` is empty while `value` is not. The existing inner loop already re-asks, and this is not an attempt.
- Empty input that falls back to a valid `default`. Nothing failed, so nothing is counted.
- If the fallback default itself makes `value_proc` raise `UsageError`, that is an invalid answer like any other and counts as one.
- Exceptions other than `UsageError` from `value_proc` (e.g. `ValueError`, `Abort`). They propagate unchanged and are never counted.

### 2.2 When the cap is hit

After incrementing, if `max_attempts is not None and counter == max_attempts`, `prompt()` raises

```python
click.UsageError("Too many invalid attempts (N).")   # N is the integer max_attempts
```

The message text is exactly `Too many invalid attempts (3).` for `max_attempts=3`. It is wrapped in `_()` and `.format`, and has no trailing newline. `ctx` is `None` when raised directly from `prompt()`, and the exception's `exit_code` is `2`.

On the attempt that reaches the cap, **nothing is echoed**: neither `Error: <message>` nor `Error: The two entered values do not match.`. Only the earlier invalid attempts (1 .. N-1) echo their error line exactly as today, to stdout, or to stderr if `err=True`.

While `counter < max_attempts`, behaviour is identical to today: echo the error and prompt again from the first question.

### 2.3 Validation

`max_attempts is not None and max_attempts < 1` raises `ValueError("max_attempts must be at least 1.")`.

- Raised at the start of `prompt()`, before any input is read or any output is written.
- Applies to `0` and negative ints.
- No other type checking is done (non-goal).
- `Option.__init__` performs the same check on `prompt_max_attempts` at construction time, with the identical message and regardless of whether `prompt` is enabled, so `click.Option(["--x"], prompt_max_attempts=0)` raises `ValueError`. The check runs even under `python -O`.

### 2.4 Defaults

`max_attempts=None` and `prompt_max_attempts=None` keep today's behaviour exactly: retry forever, until valid input or EOF.

### 2.5 EOF / interrupt

EOF or KeyboardInterrupt while reading any answer, including the confirmation answer, still raises `click.Abort` as before. It is not an attempt and no "Too many" message is produced.

### 2.6 Option integration

`Option.prompt_for_value` passes `max_attempts=self.prompt_max_attempts` to `prompt()`. It is always passed, `None` included.

- Raised `UsageError` flows through `augment_usage_errors` in `handle_parse_result`, which attaches the context. In standalone mode the command exits with **code 2**. stderr contains the usage line, the `Try 'cmd --help' for help.` hint, and the line `Error: Too many invalid attempts (2).`. It does not contain the prefix `Invalid value for`, because the error is a plain `UsageError`, not a `BadParameter`.
- With `standalone_mode=False`, a `click.UsageError` propagates with `.message == "Too many invalid attempts (2)."`.
- Earlier invalid-answer `Error: ...` lines go to stdout as today.
- Boolean-flag options use `confirm()`, which is unchanged. `prompt_max_attempts` has no effect on them.
- If `prompt` is not enabled, `prompt_max_attempts` is stored but has no effect. No error is raised.

### 2.7 Concrete examples

Let `def proc(s): raise click.UsageError('bad')` when `s != 'ok'`, otherwise return `s`.

1. `prompt('X', value_proc=proc, max_attempts=3)` with input `a\nb\nok\n` returns `'ok'`. Echoed errors: `Error: bad` twice.
2. The same call with input `a\nb\nc\n` raises `UsageError('Too many invalid attempts (3).')`. Exactly two `Error: bad` lines were echoed.
3. `max_attempts=1` with input `a\n` raises immediately and echoes no `Error:` line.
4. `prompt('X', value_proc=proc, max_attempts=3)` with input `\n\na\nok\n` returns `'ok'`. The empty lines are not counted. There is one echoed error and the attempt count at success is 1.
5. `prompt('X', default='ok', value_proc=proc, max_attempts=1)` with input `\n` returns `'ok'`.
6. `confirmation_prompt=True, max_attempts=2`, input `ok\nx\nok\ny\n`: the first pair mismatches (attempt 1) and echoes `Error: The two entered values do not match.`. The second pair mismatches (attempt 2) and raises `Too many invalid attempts (2).` with no echo. If instead the second pair were `ok\nok\n`, it returns `'ok'`.
7. `confirmation_prompt=True, max_attempts=3`, input `bad\nok\nx\nok\nok\n`: attempt 1 is a `value_proc` failure (echo `Error: bad`). The second round mismatches (echo, attempt 2). The third round succeeds and returns `'ok'`. Failures and mismatches share the counter.
8. `prompt('X', max_attempts=0)` raises `ValueError('max_attempts must be at least 1.')`.
9. `@click.option('--n', type=int, prompt=True, prompt_max_attempts=2)` with input `a\nb\n` exits with code 2. stderr contains `Error: Too many invalid attempts (2).`, and stdout contains one `Error: 'a' is not a valid integer.` line.

## 3. Edge cases and interactions

- **Repeated calls**: the counter is local to each `prompt()` call. A second call starts at 0. Each `prompt_for_value` call (one per parameter parse) is independent.
- **Ordering**: the cap is checked immediately after each invalid answer, before echoing or re-prompting.
- **`hide_input=True`**: the masking of echoed error messages is unchanged. The final "Too many invalid attempts" message never contains the user's input.
- **`err=True`**: the echoed intermediate errors go to stderr as today. The raised exception is not affected by `err`.
- **Envvars, `default_map`, command-line values**: when a value comes from any of these, no prompt happens and the attribute is never consulted. Invalid envvar or command-line values do not count as attempts, because they never go through the prompt loop.
- **`required=True` / `prompt_required=False`**: the conditions that trigger prompting are unchanged. `MissingParameter` raised from `process_value` during a prompt counts as one invalid attempt.
- **`multiple=True`**: unchanged; no special handling.
- **Help output**: `--help` is unchanged. `prompt_max_attempts` is not shown anywhere.
- **Shell completion / `resilient_parsing`**: unchanged. Prompting is skipped in resilient parsing as before.
- **`to_info_dict`**: see 1.2. Existing tests that assert exact `Option` info dicts (e.g. `tests/test_info_dict.py`) must have `"prompt_max_attempts": None` added to the expected dicts. This is a deliberate, accepted change.

## 4. Non-goals

- No `max_attempts` for `click.confirm`, boolean-flag confirm prompts, or `Argument`.
- No new exception class (e.g. no `TooManyAttempts`) and no new export from `click/__init__.py`.
- No delay, back-off or timing behaviour.
- No `default_map` / envvar configuration of the cap, and no context-wide default cap.
- No type checking of `max_attempts` beyond the `< 1` comparison.
- No change to what the `Error: ...` lines look like, and no "attempts remaining" text.

## 5. Backwards compatibility

- All existing calls to `prompt()` and `Option(...)` behave identically when the new arguments are omitted.
- Positional parameter order of `prompt()` and `Option.__init__` is unchanged.
- Existing error texts (`Error: {message}`, `Error: The two entered values do not match.`, `Error: invalid input` for confirm) are unchanged.
- `Abort` on EOF is unchanged.
- The only observable change for existing code is the extra `prompt_max_attempts` key in `Option.to_info_dict()`.

## 6. Documentation and changelog

- `docs/prompts.md`: add a short section (e.g. "Limiting Retries") showing `click.prompt(..., max_attempts=3)` and `@click.option(..., prompt=True, prompt_max_attempts=3)`. It states the exit code 2 behaviour and that empty input and defaults do not count.
- `CHANGES.md`: add an entry in a new unreleased `Version 8.6.0` section above `Version 8.5.1`, mentioning `prompt(max_attempts=...)`, `Option(prompt_max_attempts=...)` and the new `to_info_dict` key.
