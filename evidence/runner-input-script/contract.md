# Scripted prompt answers in `CliRunner`

## 1. New public names

All live in `click.testing`. Nothing is added to `click/__init__.py`.

- `CliRunner.invoke(cli, args=None, input=None, env=None, catch_exceptions=None, color=False, **extra)` accepts a new **keyword** argument `answers: Mapping[str, str] | None = None`. It is accepted as a keyword only, and it is never forwarded to `Command.main()`.
- `Result.prompts: list[str]` is a new attribute on `Result`.
- `Result.__init__` accepts a new optional keyword `prompts: list[str] | None = None`. `None` means an empty list. All existing positional and keyword uses of `Result(...)` keep working.
- `CliRunner.isolation()` is unchanged: same signature, same 3-tuple return. Scripted answers are only a feature of `invoke`.

## 2. Normal behaviour

`answers` is a mapping of key strings to answer strings. When `answers` is not `None`, scripted-answer mode is active for that one `invoke` call. Nothing carries over to later calls.

**Prompt text.** The prompt text is the exact string that Click's prompt machinery shows. This includes the suffix and any default or choices text. Examples:
- `click.prompt("Name")` shows `"Name: "`.
- `click.prompt("Name", default="x")` shows `"Name [x]: "`.
- `click.confirm("Go?")` shows `"Go? [y/N]: "`.
- An option with `prompt=True` and name `foo` shows `"Foo: "`.

**Matching.** A key matches a prompt when the key is a substring of the prompt text.
- Matching is case-sensitive.
- Keys are tried in the mapping's iteration (insertion) order, and the first matching key wins.
- The empty string `""` as a key matches every prompt.
- The answer is the key's value, used verbatim as the line typed by the user. No newline is needed in the value.
- The same key answers every prompt it matches, any number of times. Answers are never consumed.

**Visible prompts.** The prompt text is written to stdout, followed by the answer and `"\n"`. This is identical to what `input="Alice\n"` produces.
```python
@click.command()
@click.option("--name", prompt=True)
def cli(name): click.echo(f"hi {name}")
r = CliRunner().invoke(cli, answers={"Name": "Alice"})
r.output == "Name: Alice\nhi Alice\n"
r.prompts == ["Name: "]
```

**Hidden prompts** (`hide_input=True`, `click.password_option`). They are answered the same way. The output contains the prompt text followed by `"\n"` and the answer is NOT written, identical to hidden input today. The prompt text is recorded in `prompts`.

**Confirm prompts.** `click.confirm` is answered by string. `"y"` yields `True` and `"n"` yields `False`, using the normal confirm parsing. For example, `answers={"Go?": "y"}`.

**`echo_stdin=True`.** Scripted answers do not read stdin, so nothing extra is echoed. The output is the same as without `echo_stdin`.

**`Result.prompts`.**
- It is a list of the prompt texts (strings, including the suffix) in the order they were shown, one entry per display. A prompt re-shown after an invalid reply is recorded again.
- A prompt that could not be answered (see below) is also recorded, as the last entry.
- It is a fresh list per `Result`.
- It is an empty list `[]` when `answers` was not used, even if the command prompted via `input=`. It is also `[]` when `answers` is used but the command never prompts.

**Other stdin reads.** In scripted mode stdin is empty. Non-prompt reads (for example `click.getchar()` or reading `sys.stdin` directly) behave as with an empty `input`.

## 3. Errors and messages

**Both `input` and `answers` given.** `invoke` raises `ValueError("Cannot use both 'input' and 'answers'.")`. "Given" means not `None`, so `input=""` with `answers={}` raises. The error is raised before the command runs and regardless of `catch_exceptions`.

**Non-string keys or values.** `invoke` raises `TypeError("answers keys and values must be str.")` before the command runs.

**Unmatched prompt.**
- The runner writes the line `No scripted answer for prompt: 'Name: '` plus `"\n"` to stderr. The prompt text is formatted with Python `repr()`, so `'Name: '` appears with single quotes in this example. The prompt text itself is NOT written to the output first.
- The prompt then fails as if stdin hit end-of-file, so Click's standard prompt handling raises `click.Abort` inside the command.
- With `standalone_mode` default, Click then prints `Aborted!` to stderr and exits with code 1.
- Example: for `answers={"Other": "x"}` and the command above, `exit_code == 1` and `output == "No scripted answer for prompt: 'Name: '\nAborted!\n"`. `result.exception` is a `SystemExit` with code 1 and `prompts == ["Name: "]`.
- `answers={}` makes every prompt unmatched.

**Runaway guard.**
- Because answers are never consumed, an invalid answer (for example `"abc"` for an `int` prompt, or `"maybe"` for a confirm) would re-prompt forever.
- In scripted mode, the 1001st prompt shown in one invocation is not answered. The runner writes `Too many scripted prompts (limit 1000): '<prompt>'` plus `"\n"` to stderr, with the prompt formatted by `repr()`.
- That prompt fails in the same way as an unmatched one (Abort, exit code 1) and is recorded as the 1001st entry in `prompts`.
- Prompts 1 to 1000 are answered normally.

## 4. Edge cases

- `answers=None` (default) gives behaviour identical to today. This includes `input=` handling, and `prompts == []`.
- With `catch_exceptions=False`, the unmatched prompt still results in a normal `SystemExit(1)` result, because standalone mode converts Abort.
- With `standalone_mode=False` passed through `**extra`, the `Abort` propagates as an exception. It is captured in `result.exception` when `catch_exceptions` is true. The stderr message is still written.
- Multiple prompts in one command are each matched independently, in order of display.
- A key matching several prompts answers all of them, unless an earlier key matches first.

## 5. Non-goals

- No regular-expression or glob keys, and no per-key answer queues or consumption limits.
- No `answers` parameter on `CliRunner.__init__`.
- No new exception class, and no change to `isolation()`'s signature or return value.
- No mixing of scripted answers with `input`, and no fallback to stdin for unmatched prompts.
- No transcript of non-prompt output.

## 6. Backwards compatibility

- Behaviour for callers that do not pass `answers` is unchanged: output, exit codes, `Result` repr, and `isolation()` output are the same.
- The only new observable data for them is `Result.prompts == []`.
- `Result(...)` constructed the old way works unchanged.
- No help text, error message or introspection output of Click commands changes.
