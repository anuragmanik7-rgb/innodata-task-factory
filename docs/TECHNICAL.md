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
   the module still collects on the base commit and each test fails on its own.
3. **Reference solution.** A third call writes the change as exact-text edit blocks. The pipeline applies them to the base files in a
   scratch git repository and takes `git diff` as the solution patch, so the patch always applies with `git apply`. The patch is run
   in the verifier image: the feature tests must pass, then the entire existing suite must still pass. Failures are fed back to the
   solver (up to five rounds). A maintainer-style review call then rejects a patch that contains workarounds written only to keep existing tests passing
   (for example an overridden `__eq__`); the objection goes back to the solver. If the solver reports that a failing test contradicts the contract, the tests are regenerated with that
   objection. Edits are restricted to `src/`, `docs/` and `CHANGES.md`; `tests/` can never be touched by the solution.
4. **Instruction.** The task description is written from the contract and the final tests, then checked: it must not contain test file or
   function names or a diff.
5. **Fairness review.** A reviewer call lists every assertion in the tests that the description does not pin down. If there are gaps the
   description is rewritten (up to two rounds); a task whose description still leaves test assertions open is rejected.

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
(`MAX_MUTANTS` in `tfactory/stages/mutate.py`). `bytesize-param-type` reached that cap, so its score is a sample of the possible mutants, not all of them. A mutant counts as killed if any
test fails or the run times out. The score and the surviving mutants are stored in `evidence/<task>/mutation.json` and shown in the report. Surviving
mutants can be equivalent mutants, so the score is evidence of how tightly the tests pin the behaviour, not a pass/fail gate.

## 6. Variation strategy

Each candidate declares a feature area (parameter types, option rules, group behaviour, help rendering, prompting, shell completion, defaults and
configuration, context lifecycle, output utilities, testing utilities). The selector takes one task per area, requires low overlap in the source files
they change and in the vocabulary of their interfaces, and the mining prompt forbids candidates that share a core mechanic. Variation is therefore in
behaviour, rules and interactions, not wording. The report prints the pairwise overlap figures.

## 7. Cost control and repeatability

* All model calls pass one client (`tfactory/llm.py`): a ledger of every call, a hard cap of 50 USD enforced before each call by adding the call's
  worst-case cost to the ledger total, and a record/replay cache so a judge can re-run the pipeline from `llm_cache/` without a key. Repair prompts quote pytest output
  whose timings and set orderings change between runs; replay then falls back to the response recorded for the same step and says so. We replayed one task
  (`bytesize-param-type`) end to end from a fresh clone with no key: the regenerated task folder, test lists, mutation and offline results were identical
  to the committed ones (`evidence/replay-check/`). The other four tasks were not replayed.
* Docker images pin the base image tag and pytest; the task image clones click at the exact 40-character commit and verifies `HEAD`.

## 8. Assumptions and limits (stated plainly)

* The novelty check compares against the upstream history available in the local clone at generation time (`origin/main` and later commits). A feature
  that exists in a fork or an unreleased branch we did not fetch would not be detected.
* The task image downloads click from GitHub and installs pytest from PyPI when the image is built, so building needs network access; the tests themselves
  need none and the tests run offline.
* The feature ideas, contracts, tests and patches are produced by one model family. The checks around it (execution in containers, regression suite, nop/oracle,
  fairness review, mutation score) are what we rely on, not the model's judgement alone.
* Mutation survivors may be equivalent mutants; the score is indicative.
* Manual fixes: see `docs/MANUAL_FIXES.md`.

## 9. Results of the final run (starting commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1, click 8.5.1)

`tfactory run --count 5` built these five tasks. Every figure is read from `evidence/` (see `evidence/run-summary.json` and `report/index.html`).

| Task | Feature area | fail_to_pass | pass_to_pass | nop / oracle | Mutants killed | Solver rounds |
|---|---|---|---|---|---|---|
| bytesize-param-type | parameter types | 66 | 2435 | 0.0 / 1.0 | 38 of 40 | 2 |
| option-requires-if | option rules | 29 | 2436 | 0.0 / 1.0 | 31 of 32 | 1 |
| group-default-command | group behaviour | 42 | 2435 | 0.0 / 1.0 | 33 of 34 | 4 |
| prompt-max-attempts | prompting | 26 | 2436 | 0.0 / 1.0 | 18 of 18 | 3 |
| pass-parent-obj | context lifecycle | 26 | 2435 | 0.0 / 1.0 | 16 of 16 | 3 |

* Surviving mutants worth knowing about: in `bytesize-param-type` both mutants of the `gb` multiplier (`1000**3`) survive, i.e. no test covers the GB unit even though the
  description specifies it. The survivors of the other tasks are listed in `evidence/<task>/mutation.json` and in the report; we have not classified them as equivalent or not.
* `harbor lint` is clean for all five (lint is our own extra check; the guide's validation matrix is nop = 0.0 and oracle = 1.0); all feature tests also pass with the network disabled (`evidence/<task>/offline.json`).
* Variation: five different feature areas; the largest pairwise overlap of changed source files is 0.5 and the largest interface-vocabulary similarity is 0.16.
* Discarded candidates in this run (replaced automatically, listed with reasons in `evidence/run-summary.json`): `default-map-from-json-file` and
  `help-option-groups` (reference solution did not converge in five rounds), `echo-table` (description still left test assertions unpinned after revisions),
  and three candidates skipped by the diversity gate because their feature area was already taken.
* Model usage across the whole development (mining, two full runs, repair loops): 153 calls to `claude-sonnet-5-5`, 3.79 M input and 0.44 M output tokens,
  11.99 USD of the 50 USD cap (`evidence/llm_ledger.jsonl`). Building one task takes about six to eight minutes of wall-clock time.
* An earlier run produced a different set of tasks; it exposed two defects that were fixed in the pipeline before this run (a reference patch that used an
  overridden `__eq__` to keep existing tests passing, and a model reply format the parser rejected). The task folders of that run were replaced by this run's; the earlier run's evidence stays in git history (commit `7dd792e`).
