# Contract: `max_attempts` for `click.prompt` and `prompt_max_attempts` for `Option`

## 1. New public surface

No new modules, classes or functions are added. The feature adds two keyword arguments and one attribute.

### 1.1 `click.prompt` (`src/click/termui.py`)

A new keyword parameter `max_attempts: int | None = None` is added as the LAST parameter of `prompt`, after `show_choices`. It is added to both `@t.overload` signatures and to the implementation. The return type is unchanged. Existing positional order is unchanged.

```python
def prompt(text, default=None, hide_input=False, confirmation_prompt=False,
           type=None, value_proc=None, prompt_suffix=": ", show_default=True,
           err=False, show_choices=True, max_attempts: int | None = None) -> V
```

The docstring gains a `:param max_attempts:` entry and a `.. versionadded:: 8.6.0` note.

### 1.2 `click.Option` (`src/click/core.py`)

`Option.__init__` gains a keyword parameter `prompt_max_attempts: int | None = None`, placed immediately AFTER `deprecated` and before `**attrs`, so existing positional order is unchanged. The value is stored as the attribute `Option.prompt_max_attempts: int | None`. It is also usable through `@click.option(..., prompt_max_attempts=N)`, because the decorator forwards keyword arguments. The class docstring gains a `:param prompt_max_attempts:` entry.

`src/click/__init__.py` does not change, because no new exported name exists.

## 2. Behaviour of `click.prompt(max_attempts=N)`

An *invalid answer* is either of the following:

- (a) `value_proc` (or the converter derived from `type`) raises `click.UsageError` or any subclass, including `BadParameter`. This includes the case where the empty-input default is substituted and then rejected by `value_proc`.
- (b) A `confirmation_prompt` re-entry that differs from the first entry.

Rules:

1. `max_attempts=None` (the default) gives exactly today's behaviour: unlimited retries.
2. A single counter of invalid answers is kept per `prompt()` call. Value errors and confirmation mismatches share the same counter. The counter never resets during one call.
3. After each invalid answer the counter is incremented.
   - If the counter is now `< max_attempts`, the existing behaviour applies. For (a), `Error: <message>` is echoed with the existing hidden-input masking and the existing `err` routing, and the prompt repeats. For (b), `Error: The two entered values do not match.` is echoed and the prompt restarts from the first question.
   - If the counter `== max_attempts`, nothing is echoed for that final invalid answer. `click.UsageError("Too many invalid attempts (N).")` is raised, where N is the integer passed as `max_attempts`.
4. A valid answer on any attempt up to and including the Nth is returned normally, including after confirmation succeeds.
5. These inputs are NOT invalid answers and never increment the counter:
   - Empty input when there is no default. The prompt repeats silently, as today.
   - Empty input when a default exists and the default passes `value_proc`. The default is returned.
   - An empty confirmation re-entry that the existing logic re-asks.
6. EOF or KeyboardInterrupt during any read still raises `click.Abort`, regardless of the counter.
7. The raised `UsageError` has `message == "Too many invalid attempts (N)."`, `ctx is None` when raised from a direct `click.prompt` call, and `exit_code == 2`. Its `__cause__` is not specified.

Examples (with `CliRunner`, input `"a\nb\nc\n"`):

- `click.prompt("N", type=int, max_attempts=3)` echoes exactly two lines beginning `Error: 'a' is not a valid integer.` and `Error: 'b' is not a valid integer.`, then raises `UsageError("Too many invalid attempts (3).")`. No third `Error:` line appears.
- Input `"a\nb\n5\n"` with the same call returns `5`.
- `max_attempts=1` with input `"a\n"` raises immediately with no `Error:` echo.
- Confirmation case: `click.prompt("P", confirmation_prompt=True, max_attempts=2)` with input `"x\ny\nx\nz\n"`. The first mismatch echoes `Error: The two entered values do not match.`. The second mismatch raises `UsageError("Too many invalid attempts (2).")` with no echo.
- With `max_attempts=3`, input `"\n\n\n\n7\n"`, `type=int` and no default, the empty lines do not count and the result is `7`.

## 3. Validation

- `click.prompt(..., max_attempts=M)` with an int `M < 1` (0, negatives) raises `ValueError("max_attempts must be at least 1.")` BEFORE anything is read or echoed. No type check is done on non-int values. `None` is the only value meaning "unlimited".
- `Option(..., prompt_max_attempts=M)` with an int `M < 1` raises `ValueError("prompt_max_attempts must be at least 1.")` at construction time. This check is unconditional, not limited to `__debug__`.
- `prompt_max_attempts` set without `prompt` is stored and silently ignored. No error is raised.

## 4. Option integration

- When `Option.prompt_for_value` takes the non-boolean-flag path (calls `prompt`), it passes `max_attempts=self.prompt_max_attempts`. Passing `None` equals today's behaviour.
- Boolean-flag options use `confirm()`, which is unchanged and has no attempt limit. `prompt_max_attempts` has no effect on them.
- Invalid answers include `BadParameter` raised by `process_value`, for example a `Choice` miss, an `IntRange` failure, or a `required` failure on a callback. These all count.
- `Option("--n", prompt=True, type=int, prompt_max_attempts=2)`, run through `CliRunner.invoke` with input `"a\nb\n"`:
  - `exit_code == 2`.
  - The prompt text is echoed. Exactly one `Error: 'a' is not a valid integer.` line appears in the output.
  - The usage header appears, followed by the line `Error: Too many invalid attempts (2).`. This is the standard `UsageError` rendering, because `augment_usage_errors` attaches the context. It goes to stderr, which is merged into `result.output` by default.
  - The callback is not invoked.
- On success the parameter source is still `ParameterSource.PROMPT`.
- Interaction with `confirmation_prompt=True` on the option: mismatches count as in section 2.
- Interaction with `hide_input=True`: error echoes for non-final failures are masked as today. The final failure echoes nothing.
- `envvar`, `default_map` or command-line values that satisfy the option skip prompting entirely, so no attempts occur. `required`, `multiple` and shell completion are unaffected.

## 5. Introspection and help

- `Option.to_info_dict()` includes the key `"prompt_max_attempts"` (value: the int) ONLY when `self.prompt_max_attempts is not None`. When it is `None` the key is absent, so existing info dicts are byte-for-byte unchanged. `Parameter.to_info_dict` and `Argument` are unchanged.
- Help text, usage text and `repr` are unchanged.

## 6. Non-goals

- No limit on `click.confirm`, and no change to `Argument`.
- No new exception class and no new exit code.
- No timing or delay between attempts. No "attempts remaining" text.
- No environment variable and no `Context`-level setting for the limit.
- Callbacks run after the prompt returns, so their errors are not counted.
- No change to `visible_prompt_func`, `hidden_prompt_func` or readline handling.

## 7. Backwards compatibility

- Every existing call to `prompt` or `Option` without the new arguments behaves identically. This covers output text, exceptions, `to_info_dict()` and help.
- Existing error strings are unchanged.
- All existing repository tests must keep passing.

## 8. Files

- `src/click/termui.py`: the `prompt` parameter, validation and counting.
- `src/click/core.py`: `Option.__init__`, the attribute, `to_info_dict`, and the `prompt_for_value` pass-through.
- `docs/prompts.md`: a short section on limiting retries, covering both `click.prompt` and `Option` usage.
- `CHANGES.md`: a new top section `## Version 8.6.0` marked `Unreleased`, with an entry describing both arguments.