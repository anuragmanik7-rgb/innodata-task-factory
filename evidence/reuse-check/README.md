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
| Model use (mining) | 1 live call (Claude Sonnet 5.5, 12,456 input and 4,038 output tokens, 29 s, 0.07 USD) | `cachetools/llm_ledger.jsonl` (first line) |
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
* **Also shown (full builds, below):** the synthesis stages also run unchanged on cachetools. Contract, hidden tests,
  a reference solution repaired in Docker until every test passed, and mutation-guided test strengthening all worked.
* **Not shown:** no cachetools task was finished. Both full build attempts were stopped by the pipeline's own
  description checks before packaging, so packaging and the nop/oracle runs were never reached on cachetools.

## Full build attempts (`tfactory build`, 2026-12-08)

Two candidates were built end to end with `tfactory build --id <candidate>`. That command skips the five-task selection
gate. Following the pipeline's rule, a rejected candidate was not edited by hand; the next one was tried instead. The
trial was stopped after two attempts to keep within the spending agreed for it.

| Candidate | Contract and tests | Reference solution (Docker) | Mutation-guided strengthening | Description review | Cost |
|---|---|---|---|---|---|
| `ttl-refresh-on-access` (sliding TTL, behaviour change) | written | passed all tests after 3 repair rounds | 34 mutants, 30 killed; stronger tests accepted | **rejected** by the fairness review after 3 revisions: a test checks that `len()` and `currsize` count live items only, and the description never said so | 0.90 USD, 18 calls |
| `keys-ignorekey` (key function that leaves chosen arguments out) | written | passed all tests after 2 repair rounds | 47 mutants, 42 killed; stronger tests accepted | **rejected** by the spec-style lint: the description pinned the key's tuple layout and `1 == 1.0` equality, which are implementation detail rather than user-visible behaviour | 0.48 USD, 11 calls |

Evidence for each attempt is in `rejected-<candidate>/`: the contract, every repair round, the strengthening rounds,
and the build log with local paths removed.

**How this compares with click.** The committed click run discarded eight candidates on its way to five tasks, most
of them at this same description review (`docs/TECHNICAL.md` section 9). `usage-error-hints` alone needed three builds.
Two rejections in a row are within the pipeline's normal yield. They do not show a defect specific to the repository.
They also do not prove that a cachetools candidate would pass; that would need more attempts or a full `tfactory run`.

**Total model use of this trial:** 30 live calls, 1.45 USD (mining 0.07, the two builds 1.38). All of it is in
`cachetools/llm_ledger.jsonl`. The click ledger (`evidence/llm_ledger.jsonl`) is unchanged.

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
