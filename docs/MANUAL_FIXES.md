# Manual fixes and manual actions

## Task packages

None. Every file inside `tasks/` and `specs/generated/` is written by the pipeline (`tfactory run`) and has not been edited
by hand. A candidate that fails any check is discarded and replaced automatically; the discarded candidates and the
reason are in `evidence/run-summary.json`, `evidence/<candidate>/failure.txt` and the "Failure cases" section of
`report/index.html`.

## Evidence

Every file under `evidence/<task>/`, `evidence/stages/`, `evidence/prepare/`, `evidence/run-summary.json` and
`evidence/llm_ledger.jsonl` is written by the pipeline during the committed run. `evidence/agent-runs/<task>/` is written
by `tfactory agent-run`, and `evidence/replay-check/verify-*.{log,json}` by `scripts/verify-fresh-clone.*`. Two files are
written by hand and say so in their first line: `evidence/agent-runs/README.md` (analysis of the solver runs) and
`evidence/replay-check/README.md` (what each check run was and on which host).

## Manual actions by the operator (not fixes to generated files)

* Two attempts at the final run were stopped by hand because a pipeline defect discarded a good candidate, and the
  pipeline was fixed before the run that produced the committed tasks: the JSON reader took a `[]` quoted in the patch
  reviewer's prose as its answer (fixed in commit `5437f9a`), and a stray `===` line before a block terminator made a
  generated test file invalid Python (fixed in commit `2bf930e`). The ledger keeps the calls of both stopped attempts
  and of one earlier one-task trial run; they count toward the spend reported in `docs/TECHNICAL.md`.
* The committed run, the solver runs, the re-run of the validation matrix (`scripts/validate-committed.sh`) and the
  fresh-clone checks were started by hand with the commands given in `README.md` and `docs/TECHNICAL.md`.
* On the r3 set the solver run on `mutually-exclusive-group` was started three times; each time Harbor's agent setup
  timed out before the agent ran (no model call). All three are kept in
  `evidence/agent-runs/mutually-exclusive-group/r3-setup-timeout-*`.
* An earlier fresh-clone replay attempt was stopped by the host running out of virtual memory
  (`evidence/replay-check/README.md`).
* The first Git Bash fresh-clone check failed before the pipeline started because `scripts/docker-run.sh` gave
  `docker build` a path the Windows Docker client cannot open. The script (not the generator) was fixed in commit
  `33f3fda` to build from a relative context, and the check was run again; both results are kept.
* For the r4 set, the solver was run again by hand on the three tasks whose tests changed; `mutually-exclusive-group`
  was run with `--agent-setup-timeout-multiplier 3` (a `harbor run` option, added to `tfactory agent-run` in commit `f608adc`).
  The r3 solver and replay evidence was renamed with an `r3` label and kept.

## Round 5: one task replaced by an operator exclusion (no generated file edited)

An independent review of the r4 set called `prompt-choice-menu` a thin extension of `click.prompt` with `Choice` (the
pipeline's own novelty check had answered "partly" for it). The generator, its prompts and the synthesis, validation
and mutation stages were not changed, so that the other four tasks rebuild exactly. Instead:

* `tfactory run` got an opt-in option `--exclude ID` (commit `28fffdb`): the candidate is skipped before the gate and
  the skip is recorded in `evidence/stages/selection.json`, the run summary's `log` and its `options`. Without the option
  a run is unchanged. `scripts/docker-run.* all` pass extra options to `tfactory run`, and `scripts/verify-fresh-clone.*`
  read the committed run's `options` so a replay repeats the same command.
* The operator ran `tfactory prepare` and `tfactory run --count 5 --exclude prompt-choice-menu` (auto mode, the
  committed recorded answers, a key for new calls) in a fresh clone of branch `round5` at `f76252f`, outside the working
  repository. The run repeated the r4 run with recorded answers up to the excluded candidate, rebuilt the four kept task
  folders byte-identically, then tried `spinner-status` (failed, see `docs/TECHNICAL.md` section 9) and built
  `config-file-source`. 28 live calls, 1.01 USD, 65 minutes.
* What was copied from that clone into the repository, unedited: `tasks/click-cf19179/config-file-source/`,
  `specs/generated/config-file-source.json`, `evidence/config-file-source/`, `evidence/spinner-status/`,
  `evidence/agent-runs/config-file-source/`, `evidence/stages/llm-requests.json` and `selection.json`,
  `evidence/run-summary.json`, both ledgers and the 28 new `llm_cache/` files; `tasks/.../prompt-choice-menu/`, its
  spec and its evidence were removed (they stay at tag `tasks-click-8.5.1-r4`). `report/index.html` was then rebuilt
  with `tfactory report`. The clone's re-written evidence of the four kept tasks and of the seven earlier failure cases
  was not copied: those task folders, specs, test lists and results are the same as the committed r4 ones (the files
  differ only in timings, logs and line endings), so the committed r4 evidence was kept.
* Solver runs on the new task (Sonnet 5.5 and Haiku 5.5) and Haiku 5.5 runs on the four kept tasks were started by hand
  with `tfactory agent-run`.
* A probable defect was found and not fixed: `lint.unpinned_exception_types` treats any name passed to `pytest.raises`
  as an exception type, so a variable (`exc` in `spinner-status`) counts as an unnamed type and rejects the candidate.

## Change to the generator in round 4, and why

**The package now contains the tests the fairness review accepted** (`tfactory/stages/synthesize.py`, commit
`4a0e16c`, found by the operator while checking the evidence). When the fairness review asked for an assertion to be
dropped because the description will not state it, `_instruction_loop` loosened the test file and showed the looser file
to the reviewer, but returned only the description; `synthesize()` then packaged the test file as it was before the
review. So in the r2 and r3 sets the dropped assertions were recorded in `synthesis.json`
(`assertions_dropped_as_unpinned`) but still shipped, and the final "ok" verdict was about tests that were not packaged.
Examples: `assert cmd2.exclusive_sets == []` in `mutually-exclusive-group` (the one test the solver agent failed on the
r2 set) and the two `AssertionError` expectations in the r2 `group-aliases` (the two tests it failed there). The first set (tag `tasks-click-8.5.1`) was not affected: there the loop was inline and packaged the
looser tests. The loop now returns the tests. A guard was added in commit `715f1c2`: `review()` records `tests_sha256`, the sha256 of the
exact test text it sent (the request is unchanged, so recorded answers stay valid), and `synthesize()` stops the run if
the last review was not "ok" or its hash differs from the tests about to be packaged. The five tasks were regenerated
once (tag `tasks-click-8.5.1-r4`); the tests of `mutually-exclusive-group`, `path-extensions` and `prompt-choice-menu`
changed (`docs/TECHNICAL.md`, section 9). Strengthening was not re-run after loosening: it runs before the fairness
review by design, so the review has the last word on what the tests may pin; re-strengthening afterwards could add
back assertions the description does not state.

## Changes to the generator after review (round 3), and why

Problems found in the generated tasks were fixed in the generator, and the five tasks were then regenerated with one
`tfactory run` (recorded model answers reused where the request was unchanged, new calls only where it changed). No
generated file was edited by hand. All in commit `95b6b28`:

* **Environment failures stop the run** (`tfactory/sandbox.py`, `tfactory/stages/orchestrate.py`, `tfactory/cli.py`).
  Before, any exception while building a candidate discarded it, including a Docker or host failure: a replay attempt
  lost two candidates in 0 seconds to `WinError 1455` (out of virtual memory). Now Docker/Harbor errors, `MemoryError`,
  host `OSError`s, a trial without a reward and any failure while the Docker daemon is down stop the run; the CLI checks
  `docker info` first.
* **`tests/test.sh` hardening** (`tfactory/templates/test.sh`). It restored only tracked `conftest.py` and pytest
  configuration files and cleaned only `tests/`, so an agent could add an untracked `conftest.py`, `pytest.ini`,
  `sitecustomize.py` etc. elsewhere and change how the tests run. Untracked files with those names are now deleted
  anywhere in the checkout, and the script's comment says exactly what is restored and removed.
* **`task.toml` description from the final instruction** (`tfactory/stages/package.py`). It was the mined candidate's
  summary, which named `assert_ok()` for a task whose final API is `assert_success()`.
* **Exception types the description never names** (`tfactory/lint.py`, `tfactory/stages/synthesize.py`). Two
  `group-aliases` tests expected an `AssertionError` from a bare `assert` that the description never mentioned; the
  solver agent failed both. A deterministic check after the fairness review now drops such expectations (or, for other
  exception types, requires the description to name them). Dropped assertions only reach the package since the round-4
  fix above.

Earlier changes to the pipeline's own source code are in the git history of this repository.

`golden/click-duration/` is a separate, hand-built probe task that was used only to learn the Harbor 0.25 task format and to
check the validation harness before the generator existed (its validation logs are in `evidence/golden-click-duration/`).
It is not one of the five submitted tasks.
