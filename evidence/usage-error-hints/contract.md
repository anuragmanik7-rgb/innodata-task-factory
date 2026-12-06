# Contract: exception-to-exit-code mapping (`error_map`)

## 1. New public names

No new top-level names are exported from `click`. All additions are on `click.Command`, and therefore on `click.Group`, `click.CommandCollection` and every subclass.

### 1.1 Keyword argument `error_map`

`Command(name, ..., error_map=None)`

- `error_map` is accepted as a keyword argument and defaults to `None`.
- Type: `collections.abc.Mapping[type[BaseException], tuple[int, str | None]] | None`.
- `Group`, `CommandCollection`, `@click.command(...)` and `@click.group(...)` forward it to `Command`, so `@click.command(error_map={...})` and `@click.group(error_map={...})` work. `Group.command(...)` and `Group.group(...)` forward it the same way.
- Each entry maps an exception class to a tuple `(exit_code, message)`:
  - `exit_code` is an `int`. Any int is allowed, including `0` and values above 255. `bool` is not accepted.
  - `message` is a `str` or `None`.

### 1.2 Attribute `Command.error_handlers`

- Type: `dict[type[BaseException], tuple[int, str | None]]`.
- It is a new plain `dict` holding the entries of `error_map`, in the order given.
- It is `{}` when `error_map` is `None` or empty.
- It is a copy: mutating the dict passed to the constructor afterwards does not change `error_handlers`.
- It is a normal mutable attribute. Entries added or removed after construction take effect on the next run, because the registry is consulted when a command fails. Validation (1.3) happens only in the constructor.

### 1.3 Validation at construction

Validation raises `TypeError` with exactly these messages. `{key!r}` is the `repr` of the offending key or value, and `{name}` is the key's `__name__`.

- A key that is not a class, or is a class that is not a subclass of `BaseException`: `error_map keys must be exception classes, got {key!r}.`
- A value that is not a `tuple` of length 2: `error_map values must be (exit_code, message) tuples, got {value!r} for {name}.`
- A first element that is not an `int`, or is a `bool`: `error_map exit code for {name} must be an int, got {code!r}.`
- A second element that is neither `str` nor `None`: `error_map message for {name} must be a str or None, got {message!r}.`

Checks run per entry in iteration order. The first failing check raises.

### 1.4 Method `Command.error_handlers_for(ctx)`

`Command.error_handlers_for(self, ctx: Context) -> dict[type[BaseException], tuple[int, str | None]]`

- `ctx` is the context of this command.
- It returns the effective registry for a failure in this command:
  1. If `self.error_handlers` is non-empty, return a new dict equal to it.
  2. Otherwise look at `ctx.parent.command`, then `ctx.parent.parent.command`, and so on. Return a copy of the `error_handlers` of the nearest command whose registry is non-empty.
  3. If none is non-empty, return `{}`.
- Registries are never merged. The nearest non-empty registry replaces all outer ones entirely.
- The returned dict is always a new object. Mutating it does not change any command.

## 2. Behaviour in `Command.main`

The registry is consulted only inside `Command.main` (including `command(...)` call syntax, which is an alias of `main`, and `CliRunner.invoke`). It is not consulted by `Command.invoke`, `Context.invoke` or `make_context` when called directly. Exceptions propagate unchanged there.

### 2.1 Which command's registry applies

The failing command is the innermost command that was being processed when the exception was raised. Processing covers parameter parsing and callbacks, the command's callback, and any result callback of a group. The effective registry is `error_handlers_for` of that command with its context.

Examples:
- An error in a subcommand callback uses the subcommand's own registry if non-empty. Otherwise it uses the group's, then the group's parent's.
- An error raised in the group's own callback, or in a group result callback, uses the group's registry. A subcommand's registry never applies to it.
- An error in a subcommand's parameter callback, which runs while the subcommand context is being created, uses the subcommand's registry.
- The same applies to each subcommand of a chained group.

### 2.2 Which exceptions are consulted

The registry is consulted only for exceptions that are instances of `Exception` and that Click does not already handle. Never intercepted, even if mapped explicitly:
- `ClickException` and subclasses (`UsageError`, `BadParameter`, `FileError`, etc.), which keep their existing handling.
- `Abort` and `Exit`.
- `KeyboardInterrupt` and `EOFError`.
- `OSError` with `errno == errno.EPIPE`.
- `BaseException` subclasses that are not `Exception` subclasses (for example `SystemExit`, `GeneratorExit`). These can be keys but never match.

Mapping such a class is not an error. It is simply never consulted.

### 2.3 Matching

- A registry key matches if `isinstance(exc, key)` is true.
- If several keys match, the most specific wins: the key that appears earliest in `type(exc).__mro__`. With multiple inheritance this follows MRO order.
- Exact match always beats a base-class match.
- If no key matches, the exception propagates unchanged, with the same type, instance and traceback as without the feature. There is no message and no exit-code change.

### 2.4 Standalone mode (`standalone_mode=True`, the default)

When a mapped exception is matched with `(code, message)`:
1. The text is determined:
   - If `message` is `None`, the text is `str(exc)`.
   - Otherwise the text is `message` with every occurrence of the literal substring `{exc}` replaced by `str(exc)`. This is plain substring replacement, not `str.format`, so other braces are left untouched and a lone `{` or `}` is safe.
2. `Error: ` followed by the text and a newline is written to standard error. Nothing is written to stdout.
3. The process exits via `sys.exit(code)`. Under `CliRunner`, `result.exit_code == code`, and `result.exception` is the resulting `SystemExit`.

Contexts are torn down as for any other failing command. `with_resource` and `call_on_close` cleanups run, and the original exception is what they see. The message is written afterwards.

Examples:
- `error_map={FileNotFoundError: (3, None)}` and the callback raises `FileNotFoundError("no such file: x.txt")`. Stderr is `Error: no such file: x.txt\n` and the exit code is 3.
- `error_map={ValueError: (4, "bad value ({exc})")}` and the callback raises `ValueError("nope")`. Stderr is `Error: bad value (nope)\n` and the exit code is 4.
- `error_map={KeyError: (5, "failed")}` and the callback raises `KeyError("k")`. Stderr is `Error: failed\n`. The text `{exc}` is absent, so `str(exc)` is not used.
- With `message=None` and `str(exc) == ""`, stderr is `Error: \n`. With `message == ""`, stderr is also `Error: \n`.
- `error_map={OSError: (7, None), FileNotFoundError: (3, None)}` and the callback raises `FileNotFoundError`. The exit code is 3. If it raises `PermissionError`, the exit code is 7. If the registry has only `Exception: (9, "x")`, both exit with 9.
- A group with `error_map={ValueError: (4, None)}` and a subcommand without a map, raising `ValueError("a")`: exit 4. If the subcommand has `error_map={KeyError: (6, None)}`, the same `ValueError` propagates unchanged, because the group's map is not consulted.

### 2.5 Non-standalone mode (`standalone_mode=False`)

The original exception is re-raised unchanged. Nothing is printed and no `SystemExit` is raised. The registry has no effect.

## 3. Edge cases

- Empty or `None` `error_map`: no effect, behaviour is exactly as before.
- Repeated use: every failure is evaluated afresh against the current registry. The same command can be run multiple times.
- Case sensitivity and ordering: only class identity and MRO matter. Insertion order of the mapping never decides precedence.
- The same exception class registered on both a group and a subcommand: the subcommand's entry is used for subcommand failures.
- A matched exception raised after a successful `ctx.exit()` is not possible. `Exit` is never intercepted.
- Exit code `0` with a message: `Error: ...` is still printed and the process exits with 0.
- An exception raised inside a `CommandCollection` source command is handled like any subcommand, using the nearest non-empty registry on the context chain.
- `context_settings={"error_map": ...}` is not supported. It continues to fail as any unknown `Context` keyword does today. Only the command-level argument exists.

## 4. Non-goals

- No per-parameter or per-option handlers.
- No callable handlers and no format fields other than the literal `{exc}`.
- No traceback or logging control.
- No merging of group and subcommand registries.
- No changes to `ClickException.show`, usage errors, `Abort` handling, or `NoSuchCommand`.
- No new top-level exports, decorators or command-line flags.
- No registry entries added through `Context`.

## 5. Backwards compatibility

- Any command constructed without `error_map` behaves exactly as before. Unmapped exceptions propagate as before, and no existing output text, exit code, help text, repr or error message changes.
- `Command.to_info_dict`, `Group.to_info_dict`, `Context.to_info_dict` and `repr()` output are unchanged. `error_handlers` does not appear in them.
- Help output and shell completion are unchanged.
- Existing handling of `Exit`, `Abort`, `ClickException`, `KeyboardInterrupt`, `EOFError` and `EPIPE` is unchanged.
- Subclasses of `Command` or `Group` that override `__init__` and pass `**kwargs` through can accept `error_map` without other changes.

## 6. Documentation

- `docs/exceptions.md` gets a new section on `error_map`, covering matching, precedence, the `{exc}` placeholder and standalone mode. The "It raised any other exception" row of the table is updated to say that it propagates unless the failing command's registry maps it.
- `CHANGES.md` gets a new entry in the top (8.5.1) section.
