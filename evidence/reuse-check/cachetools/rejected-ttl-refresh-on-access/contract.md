# Contract: sliding expiration for `TTLCache`

## 1. New public names

| Name | Description |
|---|---|
| `cachetools.TTLCache(maxsize, ttl, timer=time.monotonic, getsizeof=None, sliding=False)` | New optional constructor argument `sliding`. It is accepted **as a keyword** (`TTLCache(10, 60, sliding=True)`). Passing it positionally is not part of the contract and is not tested. |
| `TTLCache.sliding` | Read-only property returning a `bool`. It is `True` if and only if the cache was constructed with `sliding=True` (or was copied or unpickled from such a cache). Assigning to it raises `AttributeError`. |

No new module, class, exception or function is introduced. Nothing is added to `cachetools.__all__`. In particular there is no new exception class; the name `SlidingTTLError` must NOT be created.

## 2. Behaviour

In the rules below, "now" is the value of the cache's `timer()` at the moment of the read, and "expiry" is the time at which an item becomes inaccessible. An item is live while `now < expiry` (the existing rule; an item is expired when `now == expiry`).

### 2.1 `sliding=False` (default)
The cache behaves exactly as before this change. Reads never change an item's expiry.

### 2.2 `sliding=True`: reads that renew
A successful read of a **live** item sets that item's expiry to `now + ttl`. Reads that renew:
- `cache[key]`
- `cache.get(key[, default])` when the key is present and live
- `cache.setdefault(key, default)` when the key is present and live (the existing value is returned, expiry renewed)
- `cache.items()` and `cache.values()`, which read each yielded item through `cache[key]`. Each yielded live item is renewed. This also applies to `dict(cache)`, since it reads `cache[key]` for each key.

The existing LRU re-ordering on read is unchanged.

### 2.3 Reads and operations that do NOT renew
- `key in cache` (`__contains__`)
- iterating the cache itself (`for k in cache`, `list(cache)`, `cache.keys()`), which yields keys only
- `len(cache)`, `repr(cache)`, `cache.currsize`, `cache.expire()`
- `popitem()` and `pop(key)` (the item is removed anyway)
- a read of an **expired** item: it is a miss exactly as today (`KeyError` from `cache[key]`, `default` from `get`, `__missing__` is called when overridden). The stale item's expiry is not changed and it is not resurrected.
- a read of an absent key. If a `__missing__` override stores a value, the normal `__setitem__` rule applies.

### 2.4 Setting
`cache[key] = value` (new or existing key) sets expiry to `now + ttl`, as before, in both modes.

### 2.5 Expiry ordering
After a renewal, `expire()`, `expire(time)`, `popitem()`, and lazy expiry on `__setitem__` must treat the item according to its **new** expiry. Items are removed in order of expiry, and a renewed item is never removed by an `expire(time)` call with `time < new expiry`.

If the timer has gone backwards, a renewal never shortens an item's expiry. The new expiry is the greater of `now + ttl` and the expiry of every other item currently stored. With a monotonic timer this is simply `now + ttl`.

Example (fake timer, `ttl=10`, `sliding=True`):
```
t=0: c['a']=1;  t=5: c['b']=2
t=8: c['a']        -> 1      (a now expires at 18)
t=16: c.expire()   -> [('b', 2)]   (b expired at 15)
t=17: 'a' in c     -> True
t=18: 'a' in c     -> False; c.expire() -> [('a', 1)]
```
With `sliding=False` the same script gives `c.expire()` at t=16 -> `[('a', 1), ('b', 2)]`.

### 2.6 Validation
`sliding` must be exactly a `bool` (`True` or `False`). Any other value (`None`, `0`, `1`, `"yes"`, `1.0`, ...) raises `TypeError` with the exact message `sliding must be a bool` when the cache is constructed. This check happens before any other constructor validation (e.g. before the `maxsize` check).

### 2.7 Copy and pickle
`copy.copy(cache).sliding == cache.sliding`. The copy and the original have independent item expiries: reading an item in one never renews it in the other. A pickle round trip (`pickle.loads(pickle.dumps(cache))`) preserves `sliding`.

## 3. Errors
- `TypeError("sliding must be a bool")` at construction (see 2.6).
- `AttributeError` when assigning `cache.sliding = ...`.
- No new exit codes or CLI flags.

## 4. Edge cases
- Empty cache: no change; `sliding` still reflects the value.
- Repeated reads each renew from their own `now`, so an item read every `< ttl` seconds never expires.
- With a custom non-numeric timer (e.g. `datetime`), renewal uses `timer() + ttl` in the same way as `__setitem__`.
- `getsizeof` and `maxsize` behave unchanged. Renewal does not change `currsize`.
- Subclasses overriding `expire` still receive calls with the same arguments and return values as today.

## 5. Non-goals
- No per-item or per-call sliding override, no maximum absolute lifetime cap.
- No change to `TLRUCache`, `cachetools.func.ttl_cache`, `cached` or `cachedmethod` (no new arguments).
- No new statistics or hooks. No handling of pickles made by older versions beyond what already works.

## 6. Backwards compatibility
With `sliding` omitted or `False`, every public behaviour, `repr`, error message, copy and pickle behaviour of `TTLCache` and all other classes is unchanged. `repr(cache)` is unchanged in both modes (it does not mention `sliding`). `cachetools.__version__` is unchanged. Existing tests must pass unmodified.

## 7. Documentation
The docs page updates the `TTLCache` signature, describes the `sliding` option and property (what renews and what does not), and adds a `versionadded` note. `CHANGELOG.rst` gets a new top section `v8.1.0 (UNRELEASED)` with one bullet announcing the `sliding` option for `TTLCache`.