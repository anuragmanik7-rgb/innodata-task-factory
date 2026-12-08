# Reuse check: the same pipeline on a second repository

**Why this exists.** In the organizers' explainer session, the speaker said the factory should be reusable. It should not be a
pipeline fixed to one repository, because they want to "switch to different repository" and still get tasks. This
folder records a trial on a second repository, with **no code change** to the pipeline.

**This is not part of the submission's task set.** The five submitted tasks come only from `pallets/click`, as the
guide requires. Nothing here was packaged as a task.

## What was run (2026-12-08)

The second repository is `tkem/cachetools`, a pure-Python caching library (MIT licence, pytest, `src/` layout). It is
from a different organization and a different domain than click. The trial ran at release `v8.0.5` (commit
`b8a9bd911937cfaa590fd9d5c768bcff72ccd4ae`); its upstream branch `origin/master` was at
`e1d6511a04d61a819c61691965b5bbdc7511418c`.

| Stage | Result | Evidence |
|---|---|---|
| `prepare` (verify the commit, build the verifier image from the same Dockerfile template, run the existing suite 3 times in Docker) | 40-character hash and tag resolved; clean tree; image built in 44 s; **500 existing tests passed in all 3 runs**, 0 skipped, 0 unstable | `prepare/baseline.json`, `prepare/logs/`, `state.json`, `baseline_passing.json` |
| `mine` (the model divides the library into its own feature areas, then proposes features; a deterministic filter drops any whose new names already exist at the commit, on `origin/master` or in later commits) | **8 of 8 proposed features accepted**, each in a different area; 0 dropped as already upstream; 0 malformed | `candidates.json` |
| Model use | 1 live call (Claude Sonnet 5.5, 12,456 input and 4,038 output tokens, 29 s, 0.07 USD) | `llm_ledger.jsonl` |
| Replay | `TFACTORY_LLM_MODE=replay` re-ran `mine` with no live call and produced an **identical** `candidates.json` | recorded answer in `llm_cache/` |

The areas the model found for cachetools were cache-policies, eviction-hooks, time-expiry, cache-keys,
function-decorators, method-decorators, cache-statistics, cache-persistence, func-shortcuts and cache-composition. These
are the 8 proposed features:

| Id | Area | Change kind | What it adds |
|---|---|---|---|
| `eviction-callback-keyword` | eviction-hooks | new-keyword | a callback told about every item evicted to make room (explicit `del`/`pop`/`clear` do not trigger it) |
| `cache-peek-method` | cache-policies | new-class | a lookup without side effects that does not affect eviction order |
| `cached-negative-ttl` | function-decorators | new-keyword | memoizing failing calls (negative caching) |
| `keys-ignorekey` | cache-keys | new-function | a key function that leaves arguments such as loggers or connections out of the key |
| `cache-snapshot-stats` | cache-statistics | rendering | a `describe()` method for dashboards and debugging |
| `func-cache-warm` | method-decorators | new-decorator | `cache_discard` and `cache_prime` for single argument sets |
| `tiered-cache` | cache-composition | new-class | a `TieredCache` with a front and a back cache |
| `ttl-refresh-on-access` | time-expiry | behaviour-change | a sliding-expiration mode |

## What this shows, and what it does not

* **Shown:** the first two stages run unchanged on another Python repository. Nothing in the prompts or stages names
  click. Everything the prompts need (package, public API outline, test modules, docs, changelog) is read from the
  repository at the commit (`tfactory/repo.py`). The pipeline's unit tests include a scan that the prompts and code
  hold no click-specific constants.
* **Not shown:** the later stages (gate, synthesis, packaging, nop/oracle, mutation testing) were not run on
  cachetools. No cachetools task was built, so this trial does not prove that a valid cachetools task comes out. A full
  build costs about 2 USD per task in model calls.

## What the pipeline assumes about a repository

| Generic (works for any repository) | Specific to Python projects tested with pytest |
|---|---|
| Any public GitHub repository at a 40-character commit, clean tree, baseline run 3 times | The task image is `python:3.12-slim` with `pip install -e .` and pinned pytest (`tfactory/config.py`, `tfactory/templates/Dockerfile.env`) |
| Feature areas, ideas, contracts, tests, solutions and descriptions are derived by the model from the repository | Test outcomes come from a pytest plugin, and `grade.py` reads pytest node ids |
| Novelty filter over the commit, the upstream branch (`origin/main` or `origin/master`) and later commits | Mutation operators work on the Python AST (`tfactory/templates/mutate_runner.py`) |
| Selection gate, fairness review, Harbor packaging and validation (`harbor lint`, nop, oracle), offline re-run, strict replay | Layout: a `src/` package or a top-level package directory, tests under `tests/`; the licence is read from `pyproject.toml` (otherwise `UNKNOWN`) |

The other two starter repositories (`colinhacks/zod`: TypeScript and vitest; `open-source-parsers/jsoncpp`: C++ and
ctest) would need a runner adapter that has **not been built**. That means a Dockerfile template, test-id collection
and outcome capture for that runner, the grading step, and mutation operators for that language. The stages above
would stay as they are.

## Re-running it (no API key needed)

```bash
git clone https://github.com/tkem/cachetools ../cachetools
git -C ../cachetools checkout --detach v8.0.5
git -C ../cachetools update-ref refs/remotes/origin/master e1d6511a04d61a819c61691965b5bbdc7511418c   # pin upstream as recorded
tfactory --run-dir runs/reuse-cachetools prepare --repo ../cachetools --commit v8.0.5
TFACTORY_LLM_MODE=replay tfactory --run-dir runs/reuse-cachetools mine --repo ../cachetools --count 8
git restore evidence/prepare && git clean -fdq evidence/prepare   # prepare rewrites click's baseline evidence; put it back
```

One known wart: `prepare` always writes its baseline evidence to `evidence/prepare`, the folder that holds click's
committed baseline. That is why the last line restores it, and why this trial's baseline is kept here instead.
