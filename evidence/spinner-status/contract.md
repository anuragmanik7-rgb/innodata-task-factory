# Contract: `click.status` spinner status context manager

## 1. New public names

- `click.termui.status(label, file=None, color=None, frames='|/-\\', hidden=False) -> Status`
  - `label: str`, required, may be passed positionally or as keyword. Every other parameter is keyword-capable; `file: typing.TextIO | None = None`, `color: bool | None = None`, `frames: str = '|/-\\'` (the four characters `|`, `/`, `-`, `\`), `hidden: bool = False`.
  - Returns a `Status` object, which is a context manager.
- `click.termui.Status` (class; the object returned by `status`). Exported from `click.termui` only. Re-exported as `click.status` (the function) in `src/click/__init__.py`. `click.Status` is not exported.
  - `Status.__enter__() -> Status` (returns the same object).
  - `Status.__exit__(exc_type, exc_value, tb) -> None` (always returns a falsy value; never suppresses exceptions).
  - `Status.tick(message: str | None = None) -> None`
  - `Status.succeed(message: str | None = None) -> None`
  - `Status.fail(message: str | None = None) -> None`
- Constructing via `status(...)` performs the `frames` validation immediately (not on enter) and writes nothing.

## 2. Behaviour

Definitions:
- Target stream: `file` if given, otherwise the standard output stream (as `click.echo` would choose, i.e. `sys.stdout` at the time of the call to `status`).
- "tty": the stream reports itself as an interactive terminal (using click's own tty detection, `click._compat.isatty`). CliRunner streams and StringIO are non-tty.
- Writes go through `click.echo` with the given `color` value (so ANSI codes are stripped as echo normally decides; the spinner/final text contains none by default).
- Message used in a line: the `message` argument if not `None`, else the label. An empty string message `""` is a given message and is used as-is.

### tick(message=None)
- Non-tty, or `hidden=True`: writes nothing.
- tty and not hidden and not yet finished: writes `"\r" + frame + " " + text` with no trailing newline, then flushes. `frame` is the next character of `frames`; frames cycle starting at `frames[0]` for the first tick and wrap around after the last. `text` is the message if given, else the most recent tick message if any... **No**: simplest rule: `text` is the `message` argument of this tick if not `None`, else the label. Messages are not remembered between ticks.
  - Example: `frames='|/-\\'`, label `"Work"`: ticks write `"\r| Work"`, `"\r/ Work"`, `"\r- Work"`, `"\r\\ Work"`, `"\r| Work"`.
  - Example: `tick("Step 2")` as first tick writes `"\r| Step 2"`.
- Calling `tick` after the status has finished (succeed/fail already called or block exited) does nothing.
- Frame-cycle counter advances only when a tick actually writes on a tty.

### succeed(message=None) / fail(message=None)
- Finish the status. First call (of either) wins: writes exactly one final line; any later `succeed`/`fail` calls, and the automatic call on exit, write nothing.
- `succeed` final line: `"\u2714 {msg}\n"`; `fail`: `"\u2718 {msg}\n"` (characters U+2714 and U+2718, one space, msg, newline).
- On a tty (not hidden), if at least one tick wrote a spinner line, the final output is preceded by `"\r"` and padded so it fully overwrites the last spinner line: final output is `"\r" + line_text + spaces + "\n"` where `spaces` is `max(0, len(last_spinner_text) - len(line_text))` spaces, `last_spinner_text` being the text after the leading `"\r"` of the last spinner write and `line_text` being the final line without newline. If no tick wrote on a tty, output is just `line_text + "\n"` (no `\r`). On non-tty, output is just `line_text + "\n"`.
- Both methods work whether or not the object has been entered via `with`; they do not require `with`.
- With `hidden=True` nothing is ever written (no tick, no final line), but the finished state is still tracked.

### Context manager exit
- Clean exit with no prior succeed/fail: behaves as `succeed()` (label as message).
- Exit due to any exception (including `KeyboardInterrupt`, `click.Abort`, `SystemExit`): behaves as `fail()` with label as message, then the exception propagates unchanged (`__exit__` returns a falsy value).
- If succeed/fail was already called explicitly, exit writes nothing, regardless of exception.

### Examples (non-tty `io.StringIO`)
```python
buf = io.StringIO()
with click.status("Build", file=buf) as s:
    s.tick(); s.tick("x")
buf.getvalue() == "\u2714 Build\n"

buf = io.StringIO()
with click.status("Build", file=buf) as s:
    s.succeed("Done")
buf.getvalue() == "\u2714 Done\n"

with pytest.raises(RuntimeError):
    with click.status("Build", file=buf) as s:
        raise RuntimeError
# buf == "\u2718 Build\n"
```
Example (tty-like stream, frames default, label `"Work"`): tick, tick, succeed() writes `"\r| Work"`, `"\r/ Work"`, then `"\r\u2714 Work\n"` — here the final text `"\u2714 Work"` has the same length as `"/ Work"` so no padding. With `succeed("Ok")` the final is `"\r\u2714 Ok" + 3 spaces + "\n"` (last spinner `"/ Work"` length 6, final text length 4 → 2 spaces; i.e. exactly `max(0, 6-4)=2`).

## 3. Errors

- `frames == ""` raises `ValueError` with message exactly `"frames must not be empty"`, raised from the `status(...)` call (and from `Status(...)` construction). Exit code is not applicable (plain Python exception, not a `ClickException`).
- No other new errors. A non-str `frames` is not validated beyond emptiness.

## 4. Edge cases

- `frames` may be any non-empty string, e.g. `"ab"` cycles `a`, `b`, `a`, ... (one character per frame; the string is split by characters).
- `label` empty string is allowed; final line then is `"\u2714 \n"` (check, space, newline).
- Default `file=None`: resolved to stdout when `status()` is called. Under `CliRunner` output goes to the captured stdout (non-tty).
- Repeated use: each `status(...)` call yields an independent object; re-entering a finished object writes nothing further on exit (state remains finished).
- Case sensitivity/ordering: not applicable. `succeed` then `fail` writes only the check line; `fail` then `succeed` writes only the cross line.
- Exception inside body after explicit `succeed()`: no extra output, exception propagates.
- `color` is passed to `click.echo` for every write; has no other effect.

## 5. Non-goals

- No background thread, timer, or automatic animation; frames advance only on `tick`.
- No colors/styling of the check/cross marks, no ASCII fallback for the marks, no cursor hiding/showing, no terminal-width truncation.
- No nesting support, no elapsed-time display, no `Status` export from `click`, no changes to `progressbar`.
- No stderr option (callers pass `file=`).

## 6. Backwards compatibility

No existing function, class, help text, repr, error message, or introspection output changes. The only addition to existing modules is the new names in `click.termui` and the `click.status` re-export. `progressbar` and `echo` behave exactly as before.
