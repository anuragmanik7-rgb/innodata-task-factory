# Technical explanation

This document covers what the organizers ask for in the technical explanation: design decisions, assumptions, reused
components, model choices and the variation strategy, and it declares every tool and model used. The organizer guide
(`docs/inputs/organizer-guide.pdf`) is the source of truth; `docs/REQUIREMENTS.md` maps each of its requirements to the
code that meets it.

## 1. Tools and models declared

| Item | Version / identifier | Used for |
|---|---|---|
| Claude Sonnet 5.5 (Anthropic API) | `claude-sonnet-5-5`, via the `anthropic` Python SDK | the pipeline's only generative model: candidate mining, ranking, interface contracts, tests, reference patches, task descriptions, fairness review |
| Claude Code (desktop app) with Claude Sonnet 5.5 | n/a | used by the team to write the pipeline's source code and these documents; it is not part of the pipeline at run time |
| Claude Code with Claude Opus 5.5 | n/a | used for the initial repository scaffold and build plan (git commit `9177c7e`), and as an independent review agent that scored this submission against the guide's judging criteria; not part of the pipeline at run time |
| ffmpeg | 9.0.1 | screen-recording the walkthrough video (`demo-video/tools/`); not part of the pipeline |
| Harbor | 0.25.0 | `harbor lint` and the `nop` / `oracle` validation runs |
| Docker Desktop (WSL2 backend) | engine running locally | task environments, verifier images, every test and mutation run |
| Python | 3.12 inside the task images (`python:3.12-slim`); 3.11+ for the pipeline | |
| pytest | 8.4.1, pinned in the task images | test runner used by the tasks and by the pipeline |
| Git | any recent | reading the starter repository, producing real `git diff` patches |
| Starter repository | pallets/click 8.5.1, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause | the code base the tasks are built on |

The pipeline itself uses no other model. No image or video generation is used by the pipeline. No server-side model fallback is configured:
every call is made to the model named above. The prohibited stacks named in the guide (Django, Flask, FastAPI, React, Java,
Kotlin) are not used anywhere in the pipeline, the task packages or the report (a static HTML page written with the standard
library).

## 2. Pipeline

```
prepare -> mine -> select -> [ synthesize -> package -> validate -> mutate ] x until 5 pass -> report
```

| Stage | What it does | Deterministic checks (no model involved) |
|---|---|---|
| prepare | resolves the commit to its full 40-character hash, requires a clean working tree, builds a verifier image at that commit, runs the existing suite three times | aborts if any existing test fails; keeps only tests that pass in all three runs |
| mine | one model call proposes ~14 candidate features from an outline of the code base (public API by module, test and docs listing, changelog head) | each candidate's distinctive new identifiers are searched in the base commit, on upstream `origin/main` and in the commits after the base (`git grep`, `git log -S`); any candidate whose names already exist is dropped |
| select | the model ranks candidates on realism, precise specifiability and testability | a diversity gate admits a candidate only if its feature area differs from every chosen one and source-file overlap and interface-vocabulary similarity stay under limits |
| synthesize | contract, tests, reference patch, instruction, review (section 3) | the patch is a real `git diff`; tests run in the container; see below |
| package | renders the Harbor task folder | linter-style spec checks; test lists derived inside the pinned image from repeated runs |
| validate | `harbor lint` (our own extra check, not in the guide), then the judges' exact commands for `nop` and `oracle`; then the feature tests again with Docker networking disabled (`--network none`) | accepted only if lint is clean, `nop` = 0.0, `oracle` = 1.0 and every feature test passes offline |
| mutate | mutation testing of the reference solution | recorded as evidence |
| report | static HTML summary | |

A candidate that fails at any point is discarded and the next candidate in the queue is tried. Failures are logged in
`evidence/run-summary.json` and shown in the report. No task file is edited by hand after generation.

## 3. How a task is synthesized (the part that decides quality)

1. **Contract.** A model call turns the candidate into an exact interface contract: new public names, signatures, defaults,
   quoted message texts, exit codes, edge cases, non-goals and what must stay unchanged. This is the single source of truth.
2. **Tests from the contract only.** A separate call writes the pytest file from the contract and an example of the
   repository's test style, without seeing any implementation. Tests refer to new names by attribute access inside test bodies so
   the module still collects on the base commit and each test fails on its own. A static check rejects assertions that can never fail
   (for example `assert x is None or x is not None`), and a file with fewer than eight feature tests is rejected.
3. **Reference solution.** A third call writes the change as exact-text edit blocks. The pipeline applies them to the base files in a
   scratch git repository and takes `git diff` as the solution patch, so the patch always applies with `git apply`. The patch is run
   in the verifier image: the feature tests must pass, then the entire existing suite must still pass. Failures are fed back to the
   solver (up to five rounds). A maintainer-style review call then rejects a patch that contains workarounds written only to keep existing
   tests passing (for example an overridden `__eq__`); the objection goes back to the solver. If the solver reports that a failing test contradicts the contract, the
   tests are regenerated with that objection. Edits are restricted to `src/`, `docs/` and `CHANGES.md`; `tests/` can never be touched by the solution.
4. **Mutation-guided test strengthening (one round).** The reference solution is broken one added line at a time (section 5). Every change that no test
   notices points at behaviour the tests do not pin, for example a unit that is listed but never exercised. The test writer is shown the surviving mutants and
   adds tests for them. The stronger tests are kept only if they still pass with the reference patch and the existing suite still passes; otherwise the original tests
   are kept and the log says so (`evidence/<task>/synthesis.json`, key `strengthening`).
5. **Instruction written from the contract alone.** The description is a feature request, not a transcript of the tests: a title, the problem, a requirements list,
   one or two usage examples and constraints, about 4,500 characters (hard limit 6,500). The writer never sees the tests. The text is checked: no test file or
   function names, no diff, ASCII only.
6. **Fairness review.** A reviewer call goes through every hidden test and lists each assertion the description does not pin down. Each gap is resolved one of two ways:
   *describe* (a public name, signature, default, user-facing message or interaction rule that a real user would care about: one sentence is added to the description) or *drop*
   (an incidental detail such as a regular expression, the wording of an unquoted message, ordering of unrelated output or an internal type: the test is loosened or removed, and
   the change is kept only if the tests still pass with the reference patch). Up to two revision rounds; a task whose description still leaves assertions open is rejected.
   The dropped assertions are listed in `evidence/<task>/synthesis.json` (`assertions_dropped_as_unpinned`). This keeps the description short without adding tests that
   an agent could not satisfy from the description.

## 4. Test integrity and the reward

* The verifier runs in its own container (`environment_mode = "separate"`) built from `tests/Dockerfile` with pytest pinned. The
  agent's changes leave the agent container as a git patch collected by a Harbor `verifier.collect` step; the feature test files exist only
  in the verifier image and are copied in at verification time, so the evaluated agent never sees them.
* `fail_to_pass.json` and `pass_to_pass.json` are derived inside the pinned verifier image from three runs on the base commit and three
  runs with the reference solution; a test is listed only if its outcome is the same in every run. Any existing test that passes on the base but
  not with the solution aborts packaging. Tests in the new file that already pass before the change (guards for unchanged behaviour) go to
  `pass_to_pass`.
* Reward (`tests/grade.py`): any `pass_to_pass` test not passing gives 0.0; all `fail_to_pass` tests passing gives 1.0; otherwise the share of
  `fail_to_pass` tests that pass. An environmental crash writes no reward.

## 5. Mutation testing

For each task the pipeline mutates, one change at a time, the Python lines that the reference solution adds (comparison swaps, `and`/`or`,
dropped `not`, flipped booleans and integers, `return None`, negated `if`, `+`/`-`) and reruns the feature tests, up to a cap of 40 mutants per task
(`max_mutants` in `tfactory/stages/mutate.py`; `mutation.json` records how many were eligible and whether the cap applied; in the final run no task reached it).
A mutant counts as killed if any test fails or the run times out. The same machinery is used twice: once during synthesis to strengthen the tests (section 3, step 4),
and once at the end as evidence. The score and the surviving mutants are stored in `evidence/<task>/mutation.json` and shown in the report. Surviving
mutants can be equivalent mutants, so the score is evidence of how tightly the tests pin the behaviour, not a pass/fail gate.

## 6. Variation strategy

Each candidate declares a feature area (parameter types, option rules, group behaviour, help rendering, prompting, shell completion, defaults and
configuration, context lifecycle, output utilities, testing utilities). The selector takes one task per area, requires low overlap in the source files
they change and in the vocabulary of their interfaces, and the mining prompt forbids candidates that share a core mechanic. Variation is therefore in
behaviour, rules and interactions, not wording. The report prints the pairwise overlap figures.

## 7. Cost control and repeatability

* All model calls pass one client (`tfactory/llm.py`): a ledger of every call, a hard cap of 50 USD enforced before each call by adding the call's
  worst-case cost to the ledger total, and a record/replay cache so a judge can re-run the pipeline from `llm_cache/` without a key. Repair prompts quote pytest output
  whose timings and set orderings change between runs; replay then falls back to the response recorded for the same step and says so (the fallback is by step name,
  so it is more lenient than an exact-request cache). We replayed all five tasks end to end from a fresh clone with no key: for each, the regenerated task folder (12 files),
  test lists, mutation and offline results were identical to the committed ones and nop/oracle came out 0.0/1.0 again (`evidence/replay-check/`; the log shows six
  steps that used the fallback).
* Docker images pin the base image tag and pytest; the task image clones click at the exact 40-character commit and verifies `HEAD`. The pipeline's own image pins its Python base image by digest
  and the direct dependencies by version, but not the apt packages or transitive dependencies (`requirements-tested.txt` records the versions we used).
* The pipeline can run in its own container (`Dockerfile`, `scripts/docker-run.*`; docker-outside-of-docker through the host socket). From a fresh clone in replay mode the container run
  rebuilt the five committed tasks exactly (`evidence/container-check/`).

## 8. Assumptions and limits (stated plainly)

* The novelty check compares against the upstream history available in the local clone at generation time (`origin/main` and later commits). A feature
  that exists in a fork or an unreleased branch we did not fetch would not be detected.
* The task image downloads click from GitHub and installs pytest from PyPI when the image is built, so building needs network access; the tests themselves
  need none and the tests run offline.
* The feature ideas, contracts, tests and patches are produced by one model family. The checks around it (execution in containers, regression suite, nop/oracle,
  fairness review, mutation score) are what we rely on, not the model's judgement alone.
* Mutation survivors may be equivalent mutants; the score is indicative.
* Everything was run with Docker Desktop (WSL2) on Windows 11 as the host. The pipeline code also ran on Linux inside its container, but a native Linux or macOS host has not been tried.
* Manual fixes: see `docs/MANUAL_FIXES.md`.

## 9. Results of the final run (starting commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1, click 8.5.1)

`tfactory run --count 5` built these five tasks. Every figure is read from `evidence/` (see `evidence/run-summary.json` and `report/index.html`).

| Task | Feature area | fail_to_pass | pass_to_pass | nop / oracle | Mutants killed | Solver rounds | Description (chars) | Assertions dropped as unpinned |
|---|---|---|---|---|---|---|---|---|
| bytesize-param-type | parameter types | 76 | 2435 | 0.0 / 1.0 | 35 of 35 | 2 | 5,164 | 5 |
| option-requires-if | option rules | 34 | 2435 | 0.0 / 1.0 | 25 of 27 | 3 | 5,297 | 0 |
| commands-help-sections | group behaviour | 26 | 2435 | 0.0 / 1.0 | 13 of 13 | 1 | 4,849 | 4 |
| echo-table | output utilities | 29 | 2435 | 0.0 / 1.0 | 30 of 34 | 1 | 3,930 | 0 |
| help-option-groups | help rendering | 23 | 2436 | 0.0 / 1.0 | 9 of 9 | 5 | 4,875 | 3 |

* The task descriptions are 3,900 to 5,300 characters. The previous task set (git commit `a147f74`) had descriptions of 7,900 to 11,700 characters that read more like a list of test
  cases; the generator was changed (sections 3.4 to 3.6) and all five tasks were regenerated.
* Surviving mutants: `option-requires-if` has two and `echo-table` has four; the others have none. For `option-requires-if` both survivors are in the helper that builds the quoted option hint in
  messages. Negating the `--` prefix test survives because no test declares an option with both a short and a long flag (such as `-u/--user`): a real gap in the tests. Replacing the
  `human_readable_name` fallback with `None` survives because that line is only reached for an option with no flag names, which click does not allow, so it is effectively unreachable.
  For `echo-table` three survivors only change how many empty padding cells are created beyond the column count (or the column-count floor for empty input), which never shows in the
  output, so they look equivalent; the fourth (a minimum column width of 1 instead of 0) would show for a column whose cells are all empty and is probably a test gap. This classification was made
  by reading the code, not by proof. In both tasks the strengthening round found these survivors, but the extra tests it wrote did not pass with the reference patch, so the pipeline kept the original tests
  (see `strengthening` in `evidence/<task>/synthesis.json`).
* `harbor lint` is clean for all five (lint is our own extra check; the guide's validation matrix is nop = 0.0 and oracle = 1.0); all feature tests also pass with the network disabled (`evidence/<task>/offline.json`).
* Variation: five different feature areas; the largest pairwise overlap of changed source files is 0.5 and the largest interface-vocabulary similarity is 0.3 (the gate limit is 0.35).
* Discarded candidates in this run (replaced automatically, failure traces kept in `evidence/<candidate>/failure.txt`): `group-default-command` (the reference solution did not converge in five rounds; the last
  dispute was about the exact value of `ctx.command_path`) and `default-map-from-json-file` (the description still left test assertions unpinned after the allowed revisions).
* Model usage across the whole development (mining, several full runs, repair loops): 240 calls to `claude-sonnet-5-5`, 5.72 M input and 0.68 M output tokens,
  18.27 USD of the 50 USD cap (`evidence/llm_ledger.jsonl`). Building one task takes about four to eight minutes of wall-clock time (`seconds` in `evidence/run-summary.json`).
* Earlier runs produced different task sets. They exposed defects that were fixed in the pipeline: a reference patch that used an overridden `__eq__` to keep existing tests passing,
  a model reply format the parser rejected, over-long descriptions, and tests that did not pin behaviour the description specified (for example a unit multiplier that no test covered). Each set was replaced by the next
  run's; earlier sets and their evidence stay in git history (for example `7dd792e`, `a147f74`).
