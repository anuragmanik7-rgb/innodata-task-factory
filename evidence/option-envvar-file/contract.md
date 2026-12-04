# Contract: `envvar_file` for `click.Option`

## 1. New public names

- `click.Option(..., envvar_file: str | None = None)`. A new keyword argument, accepted as a keyword. `@click.option(..., envvar_file="NAME")` passes it through to `Option`.
- `Option.envvar_file`: attribute holding the value passed to the constructor (`str | None`, default `None`).
- `to_info_dict()` of an `Option` gains an `"envvar_file"` key, but only when the feature is in use (see 4).

Nothing is added to `click/__init__.py`. `Argument` and `Parameter` do not get this keyword. Passing it to `click.Argument(...)` fails exactly as any other unknown keyword already does.

## 2. Behaviour

`envvar_file` is the exact **name of an environment variable** whose value is a **path to a file**. No suffix such as `_FILE` is added or inferred. `envvar_file="DB_PASSWORD_FILE"` means "look at the variable `DB_PASSWORD_FILE`".

### Resolution order, highest first

1. Command line (`ParameterSource.COMMANDLINE`).
2. Environment variable: the `envvar=` names, or the auto-envvar derived from `auto_envvar_prefix` (`ParameterSource.ENVIRONMENT`).
3. **`envvar_file` (new)**, reported as `ParameterSource.ENVIRONMENT`.
4. `Context.default_map` (`ParameterSource.DEFAULT_MAP`).
5. `default` (`ParameterSource.DEFAULT`).

The file is consulted only if every higher source produced no value. When a higher source wins, the file is not opened. A missing file is therefore not an error in that case.

### Reading the file

- The path is the variable's value, used as given. It is relative to the current working directory, with no `~` or `$VAR` expansion.
- The variable counts as "not set" if it is absent or its value is the empty string. Then nothing is read and resolution falls through to `default_map` and `default`.
- The file is read as UTF-8, with no newline translation. If the content ends with a single `\n`, exactly that one character is removed. All other whitespace is preserved, including leading whitespace, a `\r` before the final `\n`, and further trailing newlines. Example: `"s3cret\n"` gives `"s3cret"`, `"a\n\n"` gives `"a\n"`, `" x \n"` gives `" x "`, and `"a\r\n"` gives `"a\r"`.
- If the resulting text is the empty string (an empty file, or a file containing only `"\n"`), it is treated as not set, exactly like an empty environment variable, and resolution falls through.
- The file is read afresh on every parse.

### Value processing

The resulting text is processed exactly as if it were the value of a plain environment variable for that option. Everything that already applies to environment values applies here, and nothing extra:

- Type conversion applies. With `type=int` or `default=0`, a file containing `"42\n"` yields `42`.
- `multiple=True` or `nargs != 1`: the text is split with the type's environment-splitting rules (whitespace for most types, the OS path separator `:` for `click.Path` and `click.File`), and tuples are batched for `nargs > 1`. Example: `multiple=True`, file `"a b c\n"` gives `("a", "b", "c")`.
- Flags use the flag rules for environment values. File content `"true"` activates a boolean flag, and content equal to `flag_value` activates a non-boolean flag. Content not recognized as a flag value behaves like an unset source and falls through.
- Because the source is `ENVIRONMENT`, `prompt=` does not prompt when a file value was found. A `deprecated` option emits its usual deprecation message when the value came from the file.
- Feature-switch groups (several options sharing a name) treat a file value like any other `ENVIRONMENT` value.

### Example

```python
@click.command()
@click.option("--password", envvar="APP_PASSWORD", envvar_file="APP_PASSWORD_FILE", default="none")
def cli(password): click.echo(password)
```

| Invocation | Output |
|---|---|
| `APP_PASSWORD_FILE=/tmp/p` (file holds `hunter2\n`) | `hunter2` |
| as above plus `--password x` | `x` |
| as above plus `APP_PASSWORD=env` | `env` |
| `APP_PASSWORD_FILE=` (empty) | `none` |
| nothing set | `none` |

## 3. Errors

If the named variable is set and non-empty, no higher source supplied a value, and the file cannot be opened or read, a `click.BadParameter` is raised.

- The message is `Cannot read value file '<path>': <reason>`.
- `<path>` is the variable's value verbatim, in single quotes.
- `<reason>` is the operating system's error description (the `strerror` of the `OSError`, for example `No such file or directory` or `Is a directory`).
- If the file is not valid UTF-8, `<reason>` is the text of the decoding error.
- Because it is raised during parameter processing, it is decorated like any `BadParameter`. In standalone mode the output is `Error: Invalid value for '--password': Cannot read value file '/nope': No such file or directory`, preceded by the usual `Usage:` lines, and the exit code is 2. With `standalone_mode=False` the `BadParameter` propagates.
- With `ctx.resilient_parsing` true (for example shell completion), the file is never opened and the feature is ignored, so no error is raised.

## 4. Help and introspection

- Help: when `show_envvar=True` and `envvar_file` is a non-empty string, the bracketed extras gain `env var file: NAME`. It comes after `env var: ...` (if present) and before `default: ...`, and items are joined with `; `. Example: `[env var: APP_PASSWORD; env var file: APP_PASSWORD_FILE; default: none]`. With only `envvar_file` set the text is `[env var file: APP_PASSWORD_FILE]`.
- When `show_envvar` is false, nothing about `envvar_file` appears in help.
- `Option.to_info_dict()` contains `"envvar_file": "<name>"` only when `envvar_file` is a non-empty string. Otherwise the dict has exactly the keys it has today.
- An empty string `envvar_file=""` behaves exactly like `None` everywhere above.

## 5. Non-goals

- No automatic `<NAME>_FILE` derivation, and nothing derived from `auto_envvar_prefix`.
- No support for `Context.default_map` or `Argument` files.
- No `~`, `$VAR` or glob expansion, no stripping beyond one trailing `\n`, and no caching.
- `envvar_file` does not accept sequences of names.
- No change to `get_error_hint` or to the help-extras mapping returned by `get_help_extra`.
- No new exception types and no new `ParameterSource` member.

## 6. Backwards compatibility

When `envvar_file` is not given (or is `None` or `""`), every behaviour is unchanged. That covers parsing, value resolution, help text, `to_info_dict()` output (no new key), error messages, repr, and `ParameterSource` values. Existing tests must keep passing unchanged.