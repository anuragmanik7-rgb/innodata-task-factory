# Contract: `cachetools.keys.excludekey`

## 1. New public names

| Name | Kind | Signature / notes |
|---|---|---|
| `cachetools.keys.excludekey` | function (factory) | `excludekey(*names, positions=())` -> a key function |

- `excludekey` is listed in `cachetools.keys.__all__`. It is imported as `from cachetools.keys import excludekey`.
- `positions` is accepted only as a keyword.
- The returned key function has the signature `key(*args, **kwargs)`, the same shape as `hashkey`.
- No other public names are added. There is no new exception class. The only exceptions are the built-in `TypeError` and `ValueError` described below.
- `cachetools/__init__.py` is not changed. `keys` is already importable as `cachetools.keys`.

## 2. Normal behaviour

`excludekey(*names, positions=())` returns a function `key(*args, **kwargs)`. For every call it computes the key as follows:

1. Remove every positional argument whose zero-based index in the *original* `args` is in `positions`. Indexes always refer to the arguments as passed. They are not renumbered after removals.
2. Remove every keyword argument whose name is in `names`.
3. Return exactly `hashkey(*kept_args, **kept_kwargs)`. The remaining positional arguments keep their relative order.

The result is therefore a plain `tuple`, equal to the corresponding `hashkey` result. It is hashable if the kept arguments are hashable. Excluded arguments are never inspected, so excluded unhashable values (a dict, a connection object, ...) do not cause errors. A kept unhashable argument behaves as it does with `hashkey`: the key is returned, and hashing it fails later.

Examples:

```python
from cachetools.keys import excludekey, hashkey

k = excludekey("logger")
k(1, 2, logger="A") == k(1, 2, logger="B") == hashkey(1, 2)   # True
k(1, 2, x=3) == hashkey(1, 2, x=3)                           # True
k(1, 2) != k(1, 3)                                           # True
k(1, a=1, b=2) == k(1, b=2, a=1)                             # True (keyword order irrelevant)

k = excludekey(positions=(1,))
k(1, "x", 3) == hashkey(1, 3)                                # True
k(1, "y", 3) == k(1, "x", 3)                                 # True
k(1, "x", 4) != k(1, "x", 3)                                 # True

k = excludekey("log", positions=[0, 2])
k("a", "b", "c", "d", log=1) == hashkey("b", "d")            # True
```

With `cached`:

```python
@cached(cache={}, key=excludekey("logger"))
def f(x, logger=None): ...
```

`f(1, logger=a)` followed by `f(1, logger=b)` is a cache hit. The wrapped function is called once.

With `cachedmethod`:

```python
@cachedmethod(lambda self: self.cache, key=excludekey(positions=(0,)))
```

The key function is called as `key(self, *args, **kwargs)`. Excluding position 0 drops `self`, so the key equals `hashkey(*args, **kwargs)`. `self` need not be hashable.

## 3. Errors

Validation happens eagerly, when `excludekey(...)` is called, not when the returned key function is called. Names are checked first, in the order given. Then `positions` is checked, in iteration order. The first offending item raises.

| Condition | Exception | Message (exact) |
|---|---|---|
| a name is not a `str` (e.g. `excludekey(1)`) | `TypeError` | `name must be a string, not 'int'` (the type's `__name__` in quotes) |
| a name is the empty string | `ValueError` | `name must not be empty` |
| `positions` is not iterable (e.g. `positions=1`) | `TypeError` | `positions must be an iterable of integers` |
| a position is not an `int` (e.g. `"0"`, `1.0`, `None`) | `TypeError` | `position must be an integer, not 'str'` (the type's `__name__` in quotes) |
| a position is a `bool` (`True`/`False`) | `TypeError` | `position must be an integer, not 'bool'` |
| a position is negative | `ValueError` | `position must be non-negative` |

These are plain Python exceptions. This is a library API, so there is no CLI and no exit code. The returned key function itself raises nothing for any argument combination.

## 4. Edge cases

- No exclusions: `excludekey()` returns a key function equal to `hashkey` for every input, including keyword arguments. `excludekey()(1, a=2) == hashkey(1, a=2)`.
- An excluded index at or beyond the number of positional arguments passed is silently ignored.
- An excluded name that is not among the keyword arguments is silently ignored.
- Names apply only to keyword arguments. If a value is passed positionally, the name does not exclude it. For example, with `excludekey("x")` and `f(1)` where `x` is the first parameter, nothing is removed.
- Positions apply only to positional arguments and never to keyword arguments.
- Duplicate names or positions are allowed and have the same effect as listing them once.
- `positions` may be any iterable of ints (tuple, list, set, range, generator). It is consumed once at factory time. Later changes to a list passed in do not affect the returned function.
- Names are case-sensitive: `"Log"` does not exclude `log`.
- If all positional arguments are excluded, the key has no positional part. If all keyword arguments are excluded, the result contains no keyword marker. In both cases it equals `hashkey` of the remainder, e.g. `excludekey("a")(1, a=2) == hashkey(1)`.
- Calls with no arguments return `()`.
- Kept keyword arguments are ordered exactly as in `hashkey`, so keyword order never matters.
- The key is not typed. `1` and `1.0` give equal keys, as with `hashkey`.
- Two different returned key functions with different exclusions are independent of each other.

## 5. Non-goals

- No typed variant (nothing like `typedkey`).
- No introspection of the wrapped function's signature, and no mapping of names to positions. A name never excludes a positional argument, and a position never excludes a keyword argument.
- No negative indexes, slices, wildcard or pattern names, and no "keep only" (allow-list) mode.
- No new exception classes. `ExcludedKeyError` does not exist.
- No changes to `cached`, `cachedmethod` or the `cachetools.func` decorators, and no new attributes on the returned key function.
- A keyword argument literally named `positions` cannot be excluded through `names`, because `positions` is the factory's own keyword. This is acceptable.

## 6. Backwards compatibility

- `hashkey`, `methodkey`, `typedkey` and `typedmethodkey` behave exactly as before. Their return values, signatures and the `_HashedTuple` / kwargs-marker layout are unchanged.
- The only change to `cachetools.keys.__all__` is the addition of `"excludekey"`. `cachetools.__all__` is unchanged.
- The default `key` of `cached` and `cachedmethod` is unchanged.
- The docs gain a short `excludekey` section in the `cachetools.keys` part of `docs/index.rst`, with a `.. versionadded::` note. No existing doc text is changed.
- `CHANGELOG.rst` gets a new top section (for an unreleased next version) with an entry such as "Add ``keys.excludekey()`` for omitting selected arguments from cache keys". Existing sections are untouched.
- `__version__` is not changed.
