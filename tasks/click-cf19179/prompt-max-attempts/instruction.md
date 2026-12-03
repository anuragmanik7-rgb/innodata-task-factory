Add bounded retries to click.prompt and prompt-enabled options

Today `click.prompt()` and options declared with `prompt=True` re-ask forever when the user keeps giving invalid answers. In scripts and wizards that read from a pipe, or where a human keeps mistyping, there is no way to say "give up after N bad answers". This request adds an optional cap on invalid answers, for both the function and the option. When the cap is reached, a normal usage error is raised, so a command exits with code 2 and the usual usage message.

## Requirements

### `click.prompt` (in `click.termui`, re-exported as `click.prompt`)

- Add a new **keyword-only** parameter `max_attempts: int | None = None` at the end of the signature. Add it to both `@t.overload` stubs and to the implementation. All existing parameters keep their names, positions and defaults. The return type is unchanged.
- Document it in the docstring with a `:param max_attempts:` entry and `.. versionadded:: 8.6.0`.
- **Validation:** if `max_attempts is not None and max_attempts < 1`, raise `ValueError("max_attempts must be at least 1.")`. This happens at the very start of `prompt()`, before any input is read and before anything is written to the output. It applies to 0 and to negative ints. No other type checking is done. The check must be a real `raise`, not an `assert`.
- **Counting invalid answers:** each call to `prompt()` has its own counter, starting at 0. The counter goes up by one for each of these:
  1. `value_proc(value)` raises `UsageError` or any subclass (including `BadParameter` and `MissingParameter`). This includes the value_proc derived from `type`, and the processing used when an option prompts.
  2. With `confirmation_prompt` set, the confirmation answer differs from the first answer. Both kinds share the same counter.
- These do **not** count:
  - Empty input when there is no default (the prompt is simply asked again).
  - An empty confirmation answer when the first answer was not empty (the existing re-ask of the confirmation stays as is).
  - Empty input that falls back to a valid `default`.
  - Exceptions from `value_proc` that are not `UsageError` (for example `ValueError`, `Abort`). They propagate unchanged.
  - If the fallback default itself makes `value_proc` raise a `UsageError`, that does count as one invalid answer.
- **When the cap is hit:** right after incrementing, if `max_attempts is not None` and the counter equals `max_attempts`, raise `click.UsageError("Too many invalid attempts (N).")`, where N is the integer `max_attempts`. For `max_attempts=3` the message is exactly `Too many invalid attempts (3).` with no trailing newline. Wrap the text in `_()` and use `.format`, as the rest of click does. Raised directly from `prompt()`, the exception has `ctx` of `None` and `exit_code` 2.
- **Nothing is echoed on the attempt that reaches the cap.** Neither `Error: <message>` nor `Error: The two entered values do not match.` is printed for it. Earlier invalid attempts (1 to N-1) echo their error line exactly as today: to stdout, or to stderr when `err=True`. The raised exception does not depend on `err`. While the counter is below the cap, behaviour is as today: echo the error and ask again from the first question.
- With `hide_input=True`, masking of the echoed intermediate errors stays as it is. The "Too many invalid attempts" message never contains the user's input.
- EOF or KeyboardInterrupt while reading any answer, including the confirmation answer, still raises `click.Abort`. It is not counted and does not produce the "Too many" message.
- With `max_attempts=None` the behaviour is unchanged: retry until valid input or EOF.

### `click.Option`

- Add a constructor keyword `prompt_max_attempts: int | None = None`, placed after `deprecated` and before `**attrs`, so the existing positional order is unchanged. `@click.option(..., prompt_max_attempts=N)` must work without any change to the decorator.
- Store it as the instance attribute `Option.prompt_max_attempts`, and add the class-level annotation next to `prompt_required`.
- The constructor performs the same check: if the value is not None and is below 1, raise `ValueError("max_attempts must be at least 1.")`. This applies whether or not `prompt` is enabled, so `click.Option(["--x"], prompt_max_attempts=0)` raises. It must be a real `raise`, not an `assert`, so it also holds under `python -O`.
- Document it in the class docstring with `:param prompt_max_attempts:` and `.. versionadded:: 8.6.0`.
- `Option.to_info_dict()` gains the key `"prompt_max_attempts"` with the value of the attribute. The key is always present, `None` by default, for every Option including the automatic help option and other built-ins, whether or not prompting is on. Update the existing tests that assert exact Option info dicts (for example in `tests/test_info_dict.py`) by adding `"prompt_max_attempts": None` to the expected dicts. This is an accepted change.
- `Option.prompt_for_value` always passes `max_attempts=self.prompt_max_attempts` to `prompt()`, `None` included.
- Resulting behaviour for a prompting option:
  - The `UsageError` goes through the normal error handling that attaches the context. In standalone mode the command exits with code 2, and stderr contains the usage line, the `Try 'cmd --help' for help.` hint, and the line `Error: Too many invalid attempts (2).`. It does not contain `Invalid value for` for this error, because it is a plain `UsageError`, not a `BadParameter`.
  - With `standalone_mode=False`, a `click.UsageError` propagates, with `.message == "Too many invalid attempts (2)."`.
  - Earlier invalid-answer `Error: ...` lines still go to stdout.
  - Values from the command line, environment variables or `default_map` never go through a prompt, so the attribute is not consulted, and invalid values from those sources are not counted (they report `Invalid value for ...` as today).
  - Boolean-flag options use `confirm()`, which is unchanged; the setting has no effect on them.
  - If `prompt` is not enabled, the value is only stored and has no effect.
  - Each `prompt_for_value` call has its own independent counter.
  - `--help` output is unchanged and does not mention the setting. Conditions that trigger prompting, `multiple=True` handling and resilient parsing are unchanged. A `MissingParameter` raised while processing a prompted value counts as one invalid attempt.

## Examples

Let `proc(s)` raise `click.UsageError("bad")` unless `s == "ok"`, in which case it returns `s`.

```python
click.prompt("X", value_proc=proc, max_attempts=3)
# input "a\nb\nok\n"  -> returns "ok"; "Error: bad" echoed twice
# input "a\nb\nc\n"   -> raises UsageError("Too many invalid attempts (3).");
#                        "Error: bad" echoed only twice
# max_attempts=1, input "a\n" -> raises at once, no "Error:" line echoed
# input "\n\na\nok\n" -> returns "ok"; empty lines not counted; one "Error: bad"

click.prompt("X", default="ok", value_proc=proc, max_attempts=1)  # input "\n" -> "ok"

click.prompt("X", confirmation_prompt=True, value_proc=proc, max_attempts=2)
# input "ok\nx\nok\ny\n"  -> first mismatch echoes
#   "Error: The two entered values do not match."; second mismatch raises
#   "Too many invalid attempts (2)." with no echo
# input "ok\nx\nok\nok\n" -> returns "ok"

click.prompt("X", confirmation_prompt=True, value_proc=proc, max_attempts=3)
# input "bad\nok\nx\nok\nok\n" -> returns "ok" (one value_proc failure and
#   one mismatch share the counter)

click.prompt("X", max_attempts=0)   # ValueError("max_attempts must be at least 1.")
```

```python
@click.command()
@click.option("--n", type=int, prompt=True, prompt_max_attempts=2)
def cmd(n):
    click.echo(n)
```

With input `a` then `b`, this exits with code 2. stderr contains `Error: Too many invalid attempts (2).`, and stdout contains one `Error: 'a' is not a valid integer.` line. With input `a` then `5` it prints 5 and exits 0.

## Constraints

- Do not modify or delete existing tests, except adding the `"prompt_max_attempts": None` entries to expected Option info dicts.
- Behaviour is unchanged when the new arguments are omitted. Existing error texts, and `Abort` on EOF, stay as they are.
- Do not add a new exception class, and do not add anything to `click/__init__.py`. No `max_attempts` for `confirm`, `Argument`, or boolean-flag prompts. No timing or back-off, and no envvar or `default_map` configuration of the cap.
- Keep the change focused, with type annotations and docstrings in the project's style.
- Docs: add a short "Limiting Retries" section to `docs/prompts.md`. It shows `click.prompt(..., max_attempts=3)` and `@click.option(..., prompt=True, prompt_max_attempts=3)`, states that reaching the cap exits with code 2, and says that empty input and defaults do not count.
- Changelog: add a new unreleased `Version 8.6.0` section above `Version 8.5.1` in `CHANGES.md`. It mentions `prompt(max_attempts=...)`, `Option(prompt_max_attempts=...)` and the new `to_info_dict` key.
