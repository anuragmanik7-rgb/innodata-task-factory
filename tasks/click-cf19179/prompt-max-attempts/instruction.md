# Add `max_attempts` to `click.prompt` and `prompt_max_attempts` to `click.Option`

Today `click.prompt` retries forever when the user keeps giving invalid answers (a value that fails conversion, or a confirmation re-entry that does not match). That is fine for interactive use, but scripts, wizards and tools that pipe input into a command can end up looping until input runs out. Maintainers would like an opt-in cap on the number of invalid answers. When the cap is reached, the prompt fails with a normal usage error instead of looping. The same cap should be configurable on prompting options.

## Requirements

### `click.prompt`

Add a new keyword parameter `max_attempts: int | None = None` as the LAST parameter of `click.prompt`, after `show_choices`. Add it to both `@t.overload` signatures and to the implementation. The return type and the existing positional order do not change. Document it in the docstring with a `:param max_attempts:` entry and a `.. versionadded:: 8.6.0` note.

**What counts as an invalid answer**

- (a) `value_proc`, or the converter derived from `type`, raises `click.UsageError` or any subclass (including `click.BadParameter`). This includes the case where the empty-input default is substituted and then rejected by the conversion.
- (b) A `confirmation_prompt` re-entry that differs from the first entry.

**Counting rules**

1. `max_attempts=None` (the default) keeps today's behaviour exactly: unlimited retries.
2. One counter of invalid answers is kept per `prompt()` call. Value errors and confirmation mismatches share it. It never resets during a call.
3. After each invalid answer the counter is incremented.
   - If the counter is now less than `max_attempts`, existing behaviour applies. For (a), `Error: <message>` is echoed with the existing hidden-input masking and `err` routing, and the prompt repeats. For (b), `Error: The two entered values do not match.` is echoed and the prompt restarts from the first question.
   - If the counter equals `max_attempts`, nothing is echoed for that final invalid answer (no `Error:` line of any kind). Instead `click.UsageError("Too many invalid attempts (N).")` is raised, where N is the integer passed as `max_attempts`.
4. A valid answer on any attempt up to and including the Nth is returned normally, including after a confirmation succeeds.
5. These are NOT invalid answers and never increment the counter:
   - Empty input when there is no default (the prompt repeats silently, as today).
   - Empty input when a default exists and the default passes conversion (the default is returned).
   - An empty confirmation re-entry that the existing logic already re-asks.
6. EOF or KeyboardInterrupt during any read still raises `click.Abort`, regardless of the counter. For example, `type=int, max_attempts=5` with input `"a\n"` echoes the error for `'a'`, then hits EOF and raises `click.Abort`.
7. The raised `UsageError` has `message == "Too many invalid attempts (N)."` and `exit_code == 2`. When raised from a direct `click.prompt` call made outside any command context, `ctx` is `None`. When called inside a running command, the context is whatever the existing `UsageError` machinery attaches; do not rely on `ctx` being `None` there. Its `__cause__` is not specified.

**Validation**

`click.prompt(..., max_attempts=M)` with an int `M < 1` (0 or negative) raises `ValueError("max_attempts must be at least 1.")` BEFORE anything is read or echoed. The check happens first, so the prompt text (for example the text `N` in `click.prompt("N", ...)`) is never written, and `prompt` itself writes nothing to output, not even a newline. The input is left unread. No type check is done on non-int values. `None` is the only value meaning "unlimited".

### `click.Option`

`Option.__init__` gains a keyword parameter `prompt_max_attempts: int | None = None`, placed immediately after `deprecated` and before `**attrs`, so existing positional order is unchanged. The value is stored as the attribute `Option.prompt_max_attempts` (it is `None` when not given). It also works through `@click.option(..., prompt_max_attempts=N)`. Add a `:param prompt_max_attempts:` entry to the class docstring.

- An int `prompt_max_attempts < 1` raises `ValueError("prompt_max_attempts must be at least 1.")` at construction time. This check is unconditional (not only when `__debug__` is true).
- `prompt_max_attempts` set without `prompt` is stored and silently ignored. No error is raised.
- When the option prompts through `click.prompt` (the non-boolean-flag path), it passes `max_attempts=self.prompt_max_attempts`. `None` equals today's behaviour.
- Boolean-flag options use `confirm()`, which is unchanged and has no limit. `prompt_max_attempts` has no effect on them; for example, a prompting boolean flag with `prompt_max_attempts=1` still re-asks on an unrecognised answer such as `maybe` (as `confirm()` does today) and accepts a following `y` as True.
- Invalid answers include `BadParameter` raised while the option processes the value, for example a `Choice` miss, an `IntRange` failure, or a `required` failure. All of these count. A non-final failure is echoed as `Error: <message>` and the prompt repeats; it is not raised. For example, `IntRange(1, 3)` with `prompt_max_attempts=2` and input `"9\n2\n"` echoes one error for `9`, then returns 2 and the command succeeds with exit code 0. With a `Choice(["a", "b"])` option, `prompt_max_attempts=2` and input `"x\ny\n"`, the command exits with code 2 and the output contains `Too many invalid attempts (2).`.
- On success the parameter source is still `ParameterSource.PROMPT`.
- With `confirmation_prompt=True` on the option, mismatches count as described above. With `hide_input=True`, non-final error echoes are masked as today, and the final failure echoes nothing. For example, with `hide_input=True`, `confirmation_prompt=True`, `prompt_max_attempts=2` and input `"a\nb\nc\nd\n"`, exactly one `Error: The two entered values do not match.` line is echoed, then the command exits with code 2 and the usage error `Error: Too many invalid attempts (2).` is rendered.
- Prompting happens only when no value was supplied by any source. A value from the command line, from the option's own `envvar`, or from `default_map` skips prompting entirely, so no attempts occur and nothing is read from input; for example `--n 4` yields 4 without reading input. Conversely, environment variables that are unrelated to the option (not its `envvar`) have no effect: the option still prompts and reads its value from input as usual (for example `prompt_max_attempts=1`, `type=int`, an unrelated variable set in the environment, and input `"3\n"` yields 3). `required`, `multiple` and shell completion are unaffected.

When an option exhausts its attempts, the standard `UsageError` rendering applies, since the context is attached. For `Option("--n", prompt=True, type=int, prompt_max_attempts=2)` run with `CliRunner.invoke` and input `"a\nb\n"`:

- `exit_code == 2`.
- The prompt text is echoed, and exactly one `Error: 'a' is not a valid integer.` line appears in the output.
- The usage header appears, followed by the line `Error: Too many invalid attempts (2).` (stderr is merged into `result.output` by default).
- The command callback is not invoked.

### Introspection and help

- `Option.to_info_dict()` includes the key `"prompt_max_attempts"` (the int) ONLY when the attribute is not `None`. When it is `None` the key is absent, so existing info dicts are unchanged. `Parameter.to_info_dict` and `Argument` are unchanged.
- Help text, usage text and `repr` are unchanged. Help output must not mention attempts (the word "attempt" must not appear in it, in any case).

## Examples

With `CliRunner` and input `"a\nb\nc\n"`:

```python
click.prompt("N", type=int, max_attempts=3)
```

This echoes exactly two error lines, `Error: 'a' is not a valid integer.` and `Error: 'b' is not a valid integer.`, then raises `UsageError("Too many invalid attempts (3).")`. No error line for `'c'` appears.

- Input `"a\nb\n5\n"` with the same call returns `5`.
- `max_attempts=1` with input `"a\n"` raises immediately with no `Error:` echo.
- `click.prompt("P", confirmation_prompt=True, max_attempts=2)` with input `"x\ny\nx\nz\n"`: the first mismatch echoes `Error: The two entered values do not match.`, and the second raises `UsageError("Too many invalid attempts (2).")` with no echo.
- `click.prompt("P", confirmation_prompt=True, max_attempts=2)` with input `"x\ny\nx\nx\n"` returns `"x"` after one echoed mismatch.
- `click.prompt("N", type=int, confirmation_prompt=True, max_attempts=2)` with input `"a\n1\n2\n"`: the invalid int counts once, the mismatch counts second, so it raises with exactly one `Error:` line echoed.
- `max_attempts=3`, `type=int`, no default, input `"\n\n\n\n7\n"`: the empty lines do not count and the result is `7`.
- `type=int, default="zz", max_attempts=1` with input `"\n"` raises `Too many invalid attempts (1).`.
- `type=int, default=4, max_attempts=1` with input `"\n"` returns `4`.
- A `value_proc` that raises `click.UsageError("nope")`, with `max_attempts=2` and input `"a\nb\n"`, echoes exactly one `Error: nope` and then raises the "Too many invalid attempts (2)." error.

```python
@click.command()
@click.option("--n", prompt=True, type=int, prompt_max_attempts=2)
def cmd(n): ...
```

## Constraints

- Do not modify or delete existing tests. All existing tests must keep passing.
- Calls to `prompt` or `Option` without the new arguments must behave identically, including output text, exceptions, `to_info_dict()` and help. Existing error strings are unchanged (for example unlimited prompting still echoes one `Error: 'a' is not a valid integer.` per bad answer).
- No new exported names, so `src/click/__init__.py` does not change. No new exception class or exit code.
- Non-goals: no limit on `click.confirm`, no change to `Argument`, no delays or "attempts remaining" text, no environment variable or `Context`-level setting. Callback errors run after the prompt returns and are not counted. Do not change `visible_prompt_func`, `hidden_prompt_func` or readline handling.
- Keep the change focused and follow the project style (type annotations, `from __future__ import annotations`, docstrings).
- Add a short section to `docs/prompts.md` on limiting retries, covering both `click.prompt` and option usage.
- Add a new top section `## Version 8.6.0` marked `Unreleased` in `CHANGES.md`, with an entry describing both arguments.
