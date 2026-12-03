# Contract: `record_prompts` for `CliRunner` (prompt transcript on `Result`)

## 0. Summary
`CliRunner.invoke(..., record_prompts=True)` makes the returned `Result` carry `Result.prompts`. This is an ordered list of `(prompt_text, answer)` tuples, one per line read by `click.prompt` or `click.confirm` (including `Option(prompt=...)` and `confirmation_option`-style prompts). Tests can then assert on an interactive session without parsing `result.output`.

All changes are in `click.testing`. Nothing is added to `click/__init__.py`, because `Result` and `CliRunner` are not re-exported there.

## 1. New public names and exact signatures

### 1.1 `click.testing.CliRunner.invoke`
A new keyword parameter is inserted after `color` and before `**extra`:
```python
def invoke(
    self,
    cli: Command,
    args: str | cabc.Sequence[str] | None = None,
    input: str | bytes | t.IO[t.Any] | None = None,
    env: cabc.Mapping[str, str | None] | None = None,
    catch_exceptions: bool | None = None,
    color: bool = False,
    record_prompts: bool = False,
    **extra: t.Any,
) -> Result
```
`record_prompts` is a named parameter, so it is never forwarded to `Command.main`.

### 1.2 `click.testing.CliRunner.isolation`
```python
def isolation(
    self,
    input: str | bytes | t.IO[t.Any] | None = None,
    env: cabc.Mapping[str, str | None] | None = None,
    color: bool = False,
    record_prompts: bool = False,
) -> cabc.Generator[tuple[io.BytesIO, io.BytesIO, io.BytesIO]]
```
The yielded tuple is unchanged: `(stdout, stderr, output)` BytesIO objects.

### 1.3 `click.testing.Result.prompts`
- Instance attribute `prompts: list[tuple[str, str]]`.
- `Result.__init__` gains a trailing keyword `prompts: list[tuple[str, str]] | None = None`, placed after `exc_info`. `None` means `[]`.
- Existing positional order is unchanged.
- `invoke` always passes a fresh `list` copy, so mutating `result.prompts` never affects the runner or other results.

### 1.4 `CliRunner._prompt_log` (private, but tests may read it)
- `CliRunner.__init__` sets `self._prompt_log: list[tuple[str, str]] = []`.
- `isolation()` rebinds `self._prompt_log = []` (a new list) every time it is entered, whether or not `record_prompts` is true. This is the reset between invocations.
- While recording, entries are appended to this list.
- After `invoke(record_prompts=True)` returns, `runner._prompt_log == result.prompts`, but they are different list objects.
- After `invoke(record_prompts=False)`, `runner._prompt_log == []`.

## 2. Behaviour

### 2.1 What is recorded
One entry is appended per line read through click's visible or hidden prompt input functions. These are `termui.visible_prompt_func` and `termui.hidden_prompt_func`, which `isolation` already replaces. Concretely this covers `click.prompt`, `click.confirm`, and `Option(prompt=...)`, including `confirmation_prompt=True`. It does not cover `click.getchar`, `click.pause`, `click.edit`, or direct reads of `sys.stdin`.

**`prompt_text`.**
- Click echoes the prompt text (for example `'Name: '`) with `echo(..., nl=False)`, then calls the input function with only `" "`. The input function therefore never sees the full prompt.
- To keep the candidate's examples true, `prompt_text` is defined as follows. During recording isolation, `termui.echo` is wrapped by a pass-through function that behaves exactly like the original (same arguments, same return, same output). That wrapper remembers the most recent message echoed with `nl=False` as the *pending prompt*.
- When an input function is called with argument `p`, `prompt_text = (pending or "") + (p or "")`, and pending is then cleared.
- Last echo wins: if user code did `click.echo('x', nl=False)` right before a prompt, the prompt's own echo replaces it.
- Echoes with `nl=True` (for example error lines like `Error: ...`) do not change the pending prompt.
- The pending value is `str(message)` of the object passed to `echo`, exactly as passed. It is not ANSI-stripped. `None` is treated as `""`.
- Resulting texts: `prompt("Name")` gives `"Name: "`. `prompt("Name", default="bob")` gives `"Name [bob]: "`. `confirm("Continue?")` gives `"Continue? [y/N]: "`. `confirm("Continue?", default=True)` gives `"Continue? [Y/n]: "`. `prompt("Name", prompt_suffix="> ")` gives `"Name> "`.
- Text is whatever click produces: the trailing space comes from the `" "` that click passes. Tests must not assume more than that.

**`answer`.**
- Visible input: the raw line read from stdin with trailing `"\r"`/`"\n"` stripped (`rstrip("\r\n")`). It is not stripped of other whitespace, not lowercased, and the default is not substituted. An empty line gives `""`. For `confirm` with input `"Y\n"`, the answer is `"Y"`.
- Hidden input (`hide_input=True`, and the confirmation second prompt when hidden): the answer is always the literal `"***"` when a line was read, even if the line was empty. The real text never appears in `prompts`.
- EOF (no line available): the entry is recorded as `(prompt_text, "")`, for hidden prompts too. Then `EOFError` propagates exactly as before, which click turns into `Abort`. Result: `exit_code == 1`, `output` ends with `"Aborted!\n"`, unchanged from the existing behaviour.

### 2.2 Examples
```python
@click.command()
@click.option("--name", prompt=True)
def hello(name): click.echo(f"Hi {name}")

r = CliRunner().invoke(hello, input="Bob\n", record_prompts=True)
r.prompts == [("Name: ", "Bob")]
r.output == "Name: Bob\nHi Bob\n"   # identical to record_prompts=False

CliRunner().invoke(hello, input="Bob\n").prompts == []
```
- Several prompts are recorded in call order.
- `click.confirm("Continue?")` with input `"y\n"` gives `[("Continue? [y/N]: ", "y")]`.
- `@click.option("--pw", prompt=True, hide_input=True)` with input `"secret\n"` gives `[("Pw: ", "***")]`.
- `@click.option("--pw", prompt=True, hide_input=True, confirmation_prompt=True)` with input `"a\na\n"` gives `[("Pw: ", "***"), ("Repeat for confirmation: ", "***")]`.
- `click.prompt("Age", type=int)` with input `"x\n5\n"` gives `[("Age: ", "x"), ("Age: ", "5")]`. Every retry is recorded, and the error line is not a prompt entry.
- `click.prompt("Name")` with empty input gives `prompts == [("Name: ", "")]`, `exit_code == 1`, and `isinstance(result.exception, SystemExit)`.
- Input `"\n"` with a default `"bob"` gives `[("Name [bob]: ", "")]`, and the command still receives `"bob"`.

### 2.3 Recording flag and lifecycle
- With `record_prompts=False` (the default), nothing is patched beyond today's behaviour, and `Result.prompts == []`.
- Every `invoke` starts with an empty log. Consecutive invokes on the same runner never leak entries into each other, even if the first raised.
- With `catch_exceptions=False`, an exception propagates as before, so there is no Result. The patched `termui.echo` is still restored.
- If the command raises after some prompts, `Result.prompts` still holds the prompts recorded up to that point.
- On exit from `isolation` (normal or exceptional), `termui.echo` is restored to the exact original object.
- Nested or repeated `isolation()` calls each get their own reset log.

## 3. Errors and messages
This feature adds no new error or usage messages, exception types or exit codes. Existing messages stay unchanged, for example `"Aborted!"` on EOF and `"Error: The two entered values do not match."` for confirmation mismatch. `record_prompts` is not validated; it is used only for truthiness, so any non-bool is just truthy or falsy.

## 4. Interactions and edge cases
- **`echo_stdin=True`**: recording works the same way, and the answer is still the raw line. `output` is unchanged.
- **`color=True/False`**: recorded `prompt_text` is the message as passed to echo. It contains ANSI codes only if the application styled its prompt, and it does not depend on `color`.
- **`input` as bytes or a file object**: unchanged, and answers are decoded with `runner.charset`.
- **`envvar`, defaults, `required`, `multiple`**: if an option is satisfied by envvar or command line it does not prompt, so nothing is recorded. For `multiple=True` with prompt, one entry per line read.
- **`prompt` with `default` and `show_default=False`**: text without the default, e.g. `"Name: "`.
- **Help, shell completion, `to_info_dict`**: untouched, since these are not prompt calls and nothing in them changes.
- **`confirm(abort=True)`** answering `n`: the entry is recorded, then `Abort` as today.
- **`click.prompt(..., err=True)`**: the text is still tracked and recorded, since it also goes through `termui.echo`.
- **Prompts of two sessions in one invocation** (a command calling `prompt` several times): all appended to one flat list.

## 5. Non-goals
- No `Result.prompts` filtering, helper assertion methods, or named-tuple/dataclass type. Entries are plain 2-tuples of `str`.
- No recording of `getchar`, `pause`, `edit`, `launch`, or progress bars.
- No scripted input DSL, and no automatic feeding of input from the transcript.
- No change to `invoke`'s `extra` forwarding, and no new `CliRunner.__init__` parameter.
- No changes to `click.termui` or `click/__init__.py`.
- No recording of which stream (stdout or stderr) the prompt text went to.
- No unhiding of hidden answers, and no option to configure the mask.

## 6. Backwards compatibility
- Calls without `record_prompts` behave exactly as before: same output bytes, exit codes, exceptions, and the same `isolation` yield tuple.
- `Result(...)` can still be constructed with the old argument list.
- Existing keyword-only usage of `color` and `**extra` is unaffected.
- The existing tests in `tests/test_testing.py`, `tests/test_termui.py`, and others continue to pass.

## 7. Documentation and changelog
- `docs/testing.md`: add a short subsection under "Input Streams" describing `record_prompts` and `Result.prompts`, with the `Name: ` example and the `***` rule. Include a `versionadded` directive for 8.6.0.
- `src/click/testing.py` docstrings: add `:param record_prompts:` with `.. versionadded:: 8.6.0` for `invoke` and `isolation`, and document `Result.prompts`.
- `CHANGES.md`: add a new top section `## Version 8.6.0` / `Unreleased`, with a bullet like "`CliRunner.invoke` accepts `record_prompts=True`, and `Result.prompts` lists the `(prompt_text, answer)` pairs of every prompt."