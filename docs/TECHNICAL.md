# Technical explanation

This document covers what the organizers ask for in the technical explanation: design decisions, assumptions, reused
components, model choices and the variation strategy, and it declares every tool and model used. The organizer guide
(`docs/inputs/organizer-guide.pdf`) is the source of truth; `docs/REQUIREMENTS.md` maps each of its requirements to the
code that meets it.

## 1. Tools and models declared

| Item | Version / identifier | Used for |
|---|---|---|
| Claude Sonnet 5.5 (Anthropic API) | `claude-sonnet-5-5`, via the `anthropic` Python SDK | the pipeline's only generative model: candidate mining, ranking, the selection gate's novelty and mechanic checks, interface contracts, tests, reference patches, patch review, task descriptions, fairness review, mutant triage |
| Claude Code (CLI, installed by Harbor in the task container) with Claude Sonnet 5.5 and with Claude Haiku 5.5 | Harbor agent `claude-code`, models `anthropic/claude-sonnet-5-5` and `anthropic/claude-haiku-5-5` | the solver agent runs on finished tasks for evidence (`tfactory agent-run`, `evidence/agent-runs/`); not part of task generation |
| Claude Code (desktop app) with Claude Sonnet 5.5, Claude Opus 5.5 and Claude Fable 5.2 | n/a | used by the team to write the pipeline's source code and these documents (Fable 5.2 wrote the round-6 changes: the `--issue-style` option and `docs/PRIOR_ART.md`), and (Opus) as independent review agents that scored the submission against the guide's criteria; not part of the pipeline at run time |
| ffmpeg | 9.0.1 | screen-recording and assembling the walkthrough videos (`demo-video/tools/`); not part of the pipeline |
| Harbor | 0.25.0 | `harbor lint`, the `nop` / `oracle` validation runs, the solver agent runs |
| Docker Desktop (WSL2 backend) | engine running locally | task environments, verifier images, every test and mutation run |
| Python | 3.12 inside the task images (`python:3.12-slim`); 3.11+ for the pipeline (developed on 3.14) | |
| pytest | 8.4.1, pinned in the task images; also the pipeline's own unit tests | test runner |
| Git | any recent | reading the starter repository, producing real `git diff` patches |
| Starter repository | pallets/click 8.5.1, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause | the code base the tasks are built on |

The pipeline itself uses no other model. No image or video generation is used anywhere. No server-side model fallback is configured: every call is made to the model named above. The prohibited stacks
named in the guide (Django, Flask, FastAPI, React, Java, Kotlin) are not used in anything we wrote: the pipeline, the task
packages or the report (a static HTML page written with the standard library). `requirements-tested.txt` lists
`fastapi` only because Harbor, which the guide makes mandatory, depends on it; no code in this repository imports it.

## 2. Pipeline

```
prepare -> mine -> select/gate -> [ synthesize -> package -> validate -> mutate ] x until 5 pass -> report
```

| Stage | What it does | Deterministic checks (no model involved) |
|---|---|---|
| prepare | resolves the commit to its full 40-character hash, requires a clean working tree, builds a verifier image at that commit, runs the existing suite three times | aborts if any existing test fails; keeps only tests that pass in all three runs |
| mine | one model call first lists the code base's feature areas, then proposes 16 candidates spread over them, each with a change kind (new type, new keyword, rendering, parsing rule, testing support, integration, ...), a difficulty and the class or function it extends | each candidate's new identifiers are searched in the base commit, on upstream `origin/main` and in the commits after the base (`git grep`, `git log -S`); candidates whose names exist, or with a missing or unknown field, are dropped |
| select | the model ranks candidates on realism, precise specifiability and testability; the gate below admits them in that order | section 6 |
| synthesize | contract, tests, reference patch, strengthening, description, review (section 3) | the patch is a real `git diff`; tests run in the container; static lints |
| package | renders the Harbor task folder | spec checks; test lists derived inside the pinned image from repeated runs |
| validate | `harbor lint` (our own extra check, not in the guide), then the judges' exact commands for `nop` and `oracle`; then the feature tests again with Docker networking disabled (`--network none`) | accepted only if lint is clean, `nop` = 0.0, `oracle` = 1.0 and every feature test passes offline |
| mutate | mutation testing of the reference solution, then a model triage of every surviving mutant | section 5 |
| report | static HTML summary | |

A candidate that fails at any point is discarded and the next admitted candidate is tried. Failures are logged in
`evidence/run-summary.json` and `evidence/<candidate>/failure.txt` and shown in the report. No task file is edited by hand
after generation.

A failure of the environment is not a failure of the candidate and stops the run instead (like a strict-replay miss or
the budget cap): Docker or Harbor errors (`InfrastructureError`), `MemoryError`, any `OSError` other than a missing path
(for example Windows' `WinError 1455`, "the paging file is too small"), a nop or oracle trial that produced no reward, and
any failure after which the Docker daemon no longer answers. The stage evidence is saved and the run exits; nothing is
discarded, so a result never depends on the machine's state. Every command that starts containers first checks that
the Docker daemon answers (`docker info`) and exits with code 3 and a clear message otherwise. Progress lines (`[tfactory m:ss] stage ...`) go to stderr; nothing in the evidence depends on them.

Nothing in the pipeline's code or prompts names click: the project name, package, version, next version, changelog file,
package `__init__`, editable folders and a style example test file are all discovered from the starter repository at run
time (`tfactory/repo.py`, `project_facts`). A unit test scans the code and prompts for click-specific constants.

## 3. How a task is synthesized (the part that decides quality)

1. **Contract.** A model call turns the candidate into an exact interface contract: new public names, defaults, quoted
   message texts, exit codes, edge cases, non-goals and what must stay unchanged. It describes observable behaviour only
   (no import policy, no parameter positions beyond the public signature, no helpers). It is the single source of truth.
2. **Tests from the contract only.** A separate call writes the pytest file from the contract and one existing test file
   of the repository as a style example, without seeing any implementation. Tests refer to new names by attribute access
   inside test bodies so the module still collects on the base commit and each test fails on its own. Two static checks
   (`tfactory/lint.py`) send the file back for a rewrite (up to three attempts): assertions that can never fail (for
   example `assert x is None or x is not None`), and *implementation pins*: signature introspection (`inspect.signature`,
   `__code__`, `__defaults__`, `.parameters`), `sys.modules` or `importlib` checks, access to private names, patching the
   package's internals, reading source or doc files. A file needs at least 6 test functions and, after it runs, at least 8
   collected test items that pass with the reference solution.
3. **Reference solution.** A third call writes the change as exact-text edit blocks. The pipeline applies them to the base
   files in a scratch git repository and takes `git diff` as the solution patch, so the patch always applies with
   `git apply`. The patch is run in the verifier image: the feature tests must pass, then the entire existing suite must
   still pass. Failures are fed back to the solver (up to five rounds). A maintainer-style review call rejects a patch with
   workarounds written only to keep existing tests passing; the objection goes back to the solver. If the solver reports
   that a failing test contradicts the contract, the tests are regenerated with that objection. Edits are restricted to
   the source package, `docs/` and the changelog; `tests/` can never be touched by the solution.
4. **Mutation-guided test strengthening (one round).** The reference solution is mutated (section 5). The test writer is
   shown every surviving mutant (up to 20, with the mutated line) and adds tests for those that change behaviour the
   contract states. The stronger file is kept only if it passes with the reference patch (one repair attempt with the
   pytest output); otherwise the original tests are kept and the log says so (`evidence/<task>/synthesis.json`,
   `strengthening`).
5. **Description written from the contract alone, as a feature request.** Title, motivation (who needs it and why),
   proposal, one or two usage examples, behaviour rules, compatibility; target 4,000 characters, hard limit 6,500. The
   writer never sees the tests. An instruction lint rejects, outside code examples: placement language ("insert it after
   ..."), parameter order or position, module-level or import rules, private helper names, regular expressions and
   numeric formulas, talk about tests, more than 6 enumerated input/output pairs and more than 14 bullet points. ASCII
   only, no test file names, no diffs.
6. **Fairness review.** A reviewer call goes through every hidden test and lists each assertion the description does not
   pin down. Each gap is resolved one of two ways: *describe* (a public name, default, user-facing message or interaction
   rule a real user would care about: one sentence is added to the description) or *drop* (an incidental detail: the
   test is loosened or removed and the change is kept only if the tests still pass with the reference patch). An
   assertion about an implementation detail (placement, signature position, import policy, internal helper, exact
   regular expression) is always *drop*: a "describe" suggestion that would trip the instruction lint is converted to
   *drop* by the pipeline (`converted_to_drop` in `review.json`). Up to three review rounds; a task whose description
   still leaves assertions open is rejected. Dropped assertions are listed in `synthesis.json`. After each model
   review a deterministic check (`lint.unpinned_exception_types`) adds a gap for every test that expects an exception
   type the description never names: an expected `AssertionError` (usually a bare `assert` in the reference solution,
   which is not public behaviour) is dropped from the tests, any other type must be named in the description. The
   package is built from exactly the tests of the last accepting review: `review.json` records `tests_sha256` (the
   sha256 of the test text sent to the reviewer), and the pipeline stops if it differs from the tests it is about to
   package (in the r2 and r3 sets the tests before the review were packaged; `docs/MANUAL_FIXES.md`). The fairness
   review is still model judgement.
   **Opt-in issue style (round 6, `--issue-style ID`).** For a named candidate, steps 5 and 6 use their own prompts
   and step labels (`instruction_issue.md`, `review_issue.md`, `tests_loosen.md`), so no default request changes. The
   description is written in the voice of a user opening an issue (first person, target 2,200 and limit 3,600
   characters, at most six detail bullets, no "out of scope" list, no wording for secondary validation errors). The
   review then makes the tests fit the short description: an unpinned assertion is loosened by an edit-only model
   call that sees only the test file and the reviewer's list (it may not add or rename tests), and a test that is
   flagged again, or whose edit is unusable, is removed deterministically; "describe" is limited to three gaps per
   review; up to five rounds. The price is weaker tests on the details the description leaves open (section 9,
   mutation testing). One of the five committed tasks was built this way (`usage-error-hints`); the other four are the
   unchanged r5 packages in the default style.
7. **Package metadata.** The one-line `description` in `task.toml` is the title of the final `instruction.md`, not
   the mined candidate's summary. The `difficulty` label is the one the mining model assigned to the candidate; it is
   not measured.

## 4. Test integrity and the reward

* The verifier runs in its own container (`environment_mode = "separate"`) built from `tests/Dockerfile` with pytest
  pinned. The agent's changes leave the agent container as a git patch collected by a Harbor `verifier.collect` step; the
  feature test files exist only in the verifier image and are copied in at verification time, so the evaluated agent
  never sees them.
* `fail_to_pass.json` and `pass_to_pass.json` are derived inside the pinned verifier image from three runs on the base
  commit and three runs with the reference solution; a test is listed only if its outcome is the same in every run. Any
  existing test that passes on the base but not with the solution aborts packaging. Tests in the new file that already
  pass before the change go to `pass_to_pass`. Most are guards for unchanged behaviour, but not all: seven
  `test_validation_errors[...]` cases of `usage-error-hints` check the validation of the new `error_map` argument and
  pass on the base commit only because an unknown keyword already raises `TypeError` there. They are feature tests
  filed as regressions, so an agent that accepts `error_map` without validating it gets 0.0, not partial credit.
* Reward (`tests/grade.py`): any `pass_to_pass` test not passing gives 0.0; all `fail_to_pass` tests passing gives 1.0;
  otherwise the share of `fail_to_pass` tests that pass. An environmental crash writes no reward.
* Before the tests run, `tests/test.sh` restores the existing tests and every tracked `conftest.py`, pytest / tox /
  setup configuration file and `sitecustomize.py` / `usercustomize.py` to the base commit, and deletes every untracked
  file with one of those names anywhere in the checkout (ignored or not) and anything untracked under `tests/`. The
  agent's other changes are kept. A unit test runs exactly these lines against a planted `conftest.py`, `pytest.ini`,
  `sitecustomize.py` and `usercustomize.py` (`tests/test_package_checks.py`).

## 5. Mutation testing

For each task the pipeline mutates, one change at a time, the Python lines the reference solution adds, with 14
operators: comparison swap, boundary (`<` to `<=` and back), `and`/`or` swap, dropped `not`, flipped boolean, integer
`+1` and `-1`, string constant (`""` to `"MUTATED"`, anything else to `""`), `return None`, negated `if`, `+`/`-` swap,
statement deletion (a simple statement replaced by `pass`), dropped keyword argument and dropped positional argument.
Docstrings, annotations and format specifications are not mutated. The feature tests are rerun for each mutant with a
fixed hash seed; a mutant is killed if any test fails or the run times out.

The cap is 150 mutants per task (`MAX_MUTANTS` in `tfactory/stages/mutate.py`). If more sites are eligible, a
deterministic stratified sample is taken (operators round-robin, sites evenly spread within each operator), so every
operator is represented. `mutation.json` records `eligible`, `total` (sampled), `capped`, the sampling rule and per
operator `eligible / sampled / killed / survived`.

Every surviving mutant is then classified by a model call that sees the contract, the patch and the mutant:
`equivalent` (no observable behaviour changes), `unreachable` (the line cannot be reached through the public interface)
or `real-gap` (a behaviour the contract states that no test checks). This is model judgement, not a proof; it is stored
with the reason in `mutation.json` (`survivor_triage`) and listed in the report. The same machinery runs twice: once
during synthesis to strengthen the tests (section 3, step 4), and once at the end as evidence.

## 6. Variation strategy and the selection gate

The candidates are admitted in rank order by a gate that is the same for every project (no task-specific rules):

1. **Structural rules** (`tfactory/stages/select.py`). Against every already chosen task: a different feature area, a
   different change kind, a different extended class or function (a candidate that adds new top-level API extends
   nothing and is not compared on this rule), source-file overlap at most 0.67 and interface
   vocabulary similarity at most 0.35. A source module may be changed by at most two chosen tasks, and at most two tasks
   may share a difficulty level (relaxed to three only if the queue runs out, after mining more candidates; the run summary
   says when this happened).
2. **Behaviour-level novelty.** Paragraphs of the docs, the changelog and the source that share vocabulary with the
   candidate are retrieved, and one model call answers whether the library already offers this behaviour under another
   name. "yes" rejects the candidate.
3. **Pairwise mechanic check.** One model call writes an abstract one-sentence description of the candidate and of each
   chosen task without naming the objects they act on, then compares them. Same core mechanic or same user-visible
   behaviour rejects the candidate; an unanswered pair is not admitted.

Every decision with its reasons is in `evidence/stages/selection.json` and the report. The near-duplicate pair of the
previous submission (`commands-help-sections` and `help-option-groups`, which passed the old word-similarity gate) is a
regression test: the mechanic check rejects it from a recorded answer, while clearly different pairs are admitted
(`tests/test_select_gate.py`).

## 7. Cost control and repeatability

* All model calls pass one client (`tfactory/llm.py`): a ledger of every call, a hard cap enforced before each call by
  adding the call's worst-case cost to the ledger total, and a record/replay cache keyed by a hash of the full request.
* **Strict replay.** In `replay` mode a request that does not match a recorded one exactly stops the run. A step-label
  fallback exists only behind `--replay-fallback`; each use is printed and counted in the run summary. Repair prompts
  quote pytest output, so the output is normalised (timings, memory addresses, temporary paths, process ids) and tests
  run with `PYTHONHASHSEED=0`; the repair and strengthening prompts are therefore the same on a re-run.
* `evidence/stages/llm-requests.json` lists the committed run's model requests in order; the fresh-clone check
  (`scripts/verify-fresh-clone.ps1` / `.sh`) requires the replayed run to make exactly the same sequence, zero live
  calls, zero fallbacks and byte-identical task folders. Results: section 9.
* Docker images pin the base image tag and pytest; the task image clones click at the exact 40-character commit and
  verifies `HEAD`. The pipeline's own image pins its Python base image by digest and the direct dependencies by version,
  not the apt packages or transitive dependencies (`requirements-tested.txt` records the versions used).
* The pipeline can run in its own container (`Dockerfile`, `scripts/docker-run.*`; docker-outside-of-docker through the
  host socket, with the repository mounted at the same absolute path).

## 8. Assumptions and limits (stated plainly)

* The novelty checks compare against the upstream history available in the local clone at generation time (`origin/main`
  and later commits) and the base commit's docs and changelog. A feature in a fork or an unfetched branch would not be
  detected.
* The task image downloads click from GitHub and installs pytest from PyPI when it is built, so building needs network
  access; the tests themselves run offline.
* **Why `task.toml` says `network_mode = "public"`.** That `[environment]` setting is the baseline for the agent's
  container, and the agent being evaluated normally needs the network: a coding agent such as Claude Code is installed
  into the container during Harbor's agent setup and then calls its model API from there. Harbor 0.25 also accepts a
  per-phase override (`[agent]` / `[verifier]` `network_mode = "no-network"` or `"allowlist"` with `allowed_hosts`), and
  the generated tasks do not use it: the verifier runs in its own container, built from `tests/Dockerfile`, and the
  offline property of the tests is checked separately by re-running every feature test with Docker networking disabled
  (`evidence/<task>/offline.json`). We tried the verifier override once, by hand, on a scratch copy of `help-sections`
  outside the repository (`[verifier] network_mode = "no-network"`): Harbor started its egress-control sidecar on Docker
  Desktop and the oracle run gave reward 1.0. The committed task folders were not changed to use it (that would change
  generated files that are already validated); a generator change to emit it would be a small, separate step.
* Feature ideas, contracts, tests, patches, gate verdicts and survivor triage come from one model family. The
  deterministic checks around them (execution in containers, regression suite, nop/oracle, lints, structural gate rules,
  mutation scores) are what we rely on, not the model's judgement alone.
* Survivor classification is model judgement and is not proven.
* Difficulty labels (easy / medium / hard) are assigned by the mining model and not measured. The one-attempt solver
  runs (section 9) did not separate them: Claude Code with Sonnet 5.5 fully solved all five current tasks, including
  the two labelled hard, and in round 5 the smaller Haiku 5.5 fully solved the four kept tasks. The task added in
  round 6 (`usage-error-hints`, labelled hard, short issue-style description) was solved by Sonnet 5.5 in its single
  attempt as well; it cost that agent more than any other task (0.37 USD against 0.12 to 0.25), which is a weak
  signal, not a measurement. There is no evidence that any task is hard for a current coding agent: the tasks are
  valid but easy for them.
* **Descriptions.** One of the five descriptions (`usage-error-hints`, 3,053 characters, 453 words) is written like an
  issue. The other four are the unchanged r5 descriptions in the default style: 4,079 to 5,811 characters, a
  "Behaviour" list that states most of what the hidden tests assert, and in three cases an "Out of scope" list. They
  are precise and fair, but they read like specifications and tell an agent much of what will be checked. Rebuilding
  them in the issue style would change validated task files and needs new solver runs; it was not done in round 6
  for lack of time.
* **Novelty is checked against click only.** The name filter and the behaviour-level check look at click's own
  history, docs and source. Third-party packages are not searched. A manual check after the fact
  (`docs/PRIOR_ART.md`) found that two of the five features exist in mature third-party packages
  (`mutually-exclusive-group`: cloup, click-option-group; `config-file-source`: click-extra), one has a partial
  equivalent (`usage-error-hints`), and for two none was found; click's maintainers closed requests for three of the
  five in the past (issues 257, 1063, 386). The features are new to click, not new to the ecosystem.
* **Known defects in generated files, left as generated** (`docs/MANUAL_FIXES.md`, round 6): the reference solution
  of `config-file-source` needs `tomllib` (Python 3.11+) while click 8.5.1 supports 3.10; the description of
  `mutually-exclusive-group` names `ctx.get_parameter_source`, an implementation hint; four tests of
  `usage-error-hints` assert less than their names say (`test_exit_code_zero_and_large`,
  `test_error_handlers_is_copy_and_ordered`, `test_cleanups_run_before_message_with_original_exception`,
  `test_validation_errors`), and seven of its validation cases sit in `pass_to_pass` although they test the new feature
  (details in `docs/MANUAL_FIXES.md`).
* **Portability.** The verify scripts run a preflight (`scripts/preflight.py`) that checks Python 3.11+, the pinned
  click clone including origin/main, a reachable Docker daemon with Linux containers and compose, the socket, paths
  and disk, and stops with a stated fix. Every recorded run on our own hardware used one Windows 11 host with Docker Desktop; one run on
  GitHub's Linux runner also passed (section 9). The macOS steps in `docs/PORTABILITY.md` have not been run.
* The behaviour-level novelty check and the fairness review are model judgements. The novelty check may answer
  "partly" (the library offers a related but not the same behaviour); "partly" is admitted, only "yes" rejects.
* Everything was run on one Windows 11 machine with Docker Desktop (WSL2). The task, verifier and agent containers are
  Linux. The pipeline was run natively on Windows and, for the fresh-clone checks, in its own Linux container
  (section 9). The bash scripts were run under Git Bash on that Windows host and once natively on GitHub's Linux runner
  (ubuntu-latest, section 9); a macOS host has not been tried.
* Manual fixes: see `docs/MANUAL_FIXES.md`.

## 9. Results of the committed run

Starting commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (click 8.5.1). The current set (tag
`tasks-click-8.5.1-r6`) comes from one `tfactory prepare` plus `tfactory run --count 5` with six `--exclude` options
and `--issue-style usage-error-hints` (`docs/MANUAL_FIXES.md`, round 6; the exact command is in `README.md` and in
`evidence/run-summary.json`, `options`), run in `auto` mode in the pipeline's container (`scripts/docker-run.sh all`)
in a scratch clone of branch `round6`: 46 minutes, 5 of 5 built, 8 live calls (0.08 USD) and 186 recorded answers reused, 0 fallbacks. Up to the first excluded candidate the run
repeated the r5 run request for request; the four kept tasks were rebuilt from recorded answers and are byte-identical
to r5 (checked with `git status` after copying nothing of them). `usage-error-hints` had been built just before in the
same clone with `tfactory build --id usage-error-hints --issue-style` (three attempts, 2.19 USD in all, see below), so
the run reused those answers too; its live calls were gate checks whose list of already chosen tasks had changed.
Every figure below is read from `evidence/` (`run-summary.json`, `<task>/*.json`, `stages/selection.json`) and is also
in `report/index.html`. The per-task evidence of the four kept tasks is the committed evidence of the r4 run
(`mutually-exclusive-group`, `path-extensions`, `runner-assert-helpers`) and of the r5 run (`config-file-source`): same
task folders, test lists and results.

| Task | Area / change kind / difficulty | Source files changed (lines) | f2p / p2p | nop / oracle | Mutants killed (eligible) | Survivors (triage) | Solver rounds | Description chars | Assertions dropped |
|---|---|---|---|---|---|---|---|---|---|
| mutually-exclusive-group | option behaviour / new decorator / hard | `core.py`, `decorators.py`, `__init__.py` (121) | 35 / 2435 | 0.0 / 1.0 | 89 of 90 (90) | 1 real gap | 3 | 5,811 | 1 |
| usage-error-hints (new in r6, issue style) | error reporting / behaviour change / hard | `core.py` (129) | 41 / 2441 | 0.0 / 1.0 | 89 of 109 (109) | 20 real gaps | 2 | 3,053 | 11 (all loosened by the edit-only call, no test removed) |
| path-extensions | parameter types / parsing rule / easy | `types.py` (81) | 43 / 2435 | 0.0 / 1.0 | 70 of 73 (73) | 2 equivalent, 1 real gap | 1 | 4,079 | 7 |
| runner-assert-helpers | testing support / testing support / easy | `testing.py` (106) | 36 / 2435 | 0.0 / 1.0 | 67 of 69 (69) | 2 real gaps | 1 | 4,256 | 0 |
| config-file-source | file and environment handling / integration / medium | `utils.py`, `__init__.py` (69) | 31 / 2435 | 0.0 / 1.0 | 40 of 41 (41) | 1 equivalent | 1 | 4,868 | 0 |

(Source lines are added plus removed lines in the package, without docs and changelog. "f2p / p2p" are the
`fail_to_pass` and `pass_to_pass` test counts. Difficulty labels are the mining model's, not measured. "Assertions
dropped" are the assertions the fairness review asked to loosen or remove; since round 4 the package contains the tests
after that change.)

* **What changed against r5 (tag `tasks-click-8.5.1-r5`).** `help-sections` (a `help_section` keyword on options; 34
  source lines, 21 feature tests; option groups in help exist in several third-party packages) is replaced by
  `usage-error-hints`: a new keyword `error_map` on `Command` (forwarded by `Group`, `CommandCollection` and the
  decorators) that maps exception classes to `(exit_code, message)`, so that an ordinary exception raised in a
  callback ends as `Error: ...` on stderr with that exit code instead of a traceback. It changes what `Command.main`
  does in standalone mode (opt-in), with rules on which command's registry applies in nested and chained groups,
  most-specific-class matching, and the exceptions click already handles staying as they are. Measured against the
  task it replaces: 41 vs 21 feature tests, 129 vs 34 changed source lines (still one module, `core.py`, plus docs and
  changelog; it is larger, not cross-module), 2 solver rounds each, description 3,053 vs 3,971 characters (453 vs
  570 words) in the issue style, mutants 89 of 109 vs 33 of 33. The lower mutation score is the cost of the
  short description: 11 of the 20 survivors change the text of validation errors that the description deliberately
  does not word. The behaviour-level novelty check answered "no" for it. Claude Code with Sonnet 5.5 solved it in one attempt
  (0.37 USD, the most expensive solver run of the set), so it is not shown to be hard.
* **What changed in r5 against r4 (tag `tasks-click-8.5.1-r4`).** `prompt-choice-menu` (a numbered menu prompt, novelty
  "partly") is replaced by `config-file-source`: a new `click.load_default_map(paths, section=None)` that reads the first
  existing TOML file of a list, selects a dotted section, converts hyphenated keys and returns a dict for
  `context_settings={"default_map": ...}`. The behaviour-level novelty check answered "no" for it (no file-reading
  default source exists in click; `default_map` must be built in code). It is a new feature area and change kind
  (integration) and changes a module no other task touches (`utils.py`). Measured against the task it replaces: 31 vs 33
  feature tests, 40 of 41 vs 64 of 64 mutants killed (the survivor is a string argument of `t.cast`, equivalent), 4,868
  vs 4,497 description characters, 722 vs 705 words, 53 vs 79 backtick-quoted literals in the description. Both solver
  agents solved it on the first attempt, as they did the task it replaces, so it is not measurably harder. The reference
  solution imports `tomllib` inside the function, so the feature needs Python 3.11+ at call time, while click 8.5.1
  supports 3.10 (the task image uses 3.12). The other four task folders are byte-identical to r4.
* **What changed in r4 against r3 (tag `tasks-click-8.5.1-r3`).** A generator defect is fixed
  (`docs/MANUAL_FIXES.md`, round 4): in r2 and r3 the assertions the fairness review dropped were recorded but still
  shipped. The same five tasks were rebuilt; descriptions and reference solutions are unchanged, and the tests of three
  tasks now are the ones the review accepted:
  * `mutually-exclusive-group`: `assert cmd2.exclusive_sets == []` (a second `@command` on the same function gets no
    declarations, which the description does not say) is removed. f2p stays 35. The mutant that deletes
    `del f.__click_exclusive__` now survives (triaged as a real gap): 89 of 90 instead of 90 of 90.
  * `path-extensions`: exact error-message texts and the `5` / `None` invalid-suffix cases are loosened or removed;
    f2p 50 to 43 (eight test ids removed or merged, one added). Mutants unchanged, 70 of 73.
  * `prompt-choice-menu`: `assert r.stderr == ""` is removed. Mutants unchanged, 64 of 64.
  * `help-sections` and `runner-assert-helpers`: task folders byte-identical to r3.
* **Validation.** `harbor lint` clean, nop 0.0 and oracle 1.0 for all five during the run; every feature test also
  passes with Docker networking disabled (`evidence/<task>/offline.json`). After the tasks were committed, the
  organizers' two commands were run again on the committed folders, one at a time, into a fresh output folder
  (`scripts/validate-committed.sh` at commit `5eda65e`; `evidence/final-check/summary.json` and `validate.log`): nop 0.0
  and oracle 1.0 for all five (r4 folders). That run covers three of the current tasks (`mutually-exclusive-group`,
  `path-extensions`, `runner-assert-helpers`). The two newer tasks were checked the same way afterwards, with the
  same script naming the task ids and another output folder (`TFACTORY_FINAL_CHECK_DIR=evidence/final-check-r6
  scripts/validate-committed.sh usage-error-hints config-file-source`; `evidence/final-check-r6/summary.json` and
  `validate.log`, repository HEAD `954869a`, 2026-12-06): nop 0.0 and oracle 1.0 for both. So all five current task
  folders have an after-commit nop and oracle run. (The first folder is named for the r4 run and is left as it was
  recorded; the three older tasks' folders are byte-identical since.) The fresh-clone replay of the r6 round runs nop
  and oracle again as part of the rebuild.
* **Variation.** Five feature areas (option behaviour, error reporting, parameter types, testing support, file and
  environment handling) and five change kinds (new decorator, behaviour change, parsing rule, testing support,
  integration); three tasks extend three different existing classes
  (`Path`, `Result`, `Command`), as recorded in `extension_point` of `evidence/run-summary.json`
  (`click.types.Path`, `click.testing.Result`, `click.core.Command.main`); `mutually-exclusive-group` records `new` (a
  new decorator); `config-file-source` records `click.core.Context` because its result feeds `Context.default_map`,
  but what it adds is a stand-alone function in `utils.py`, so in the code it is new public API like the decorator.
  Two hard, one medium, two easy (model-assigned, not measured); 69 to 129 source lines, one task spanning three
  modules. Main source modules: four distinct ones for five tasks, because `mutually-exclusive-group` and
  `usage-error-hints` both have `core.py` as their main module (`core.py`, `types.py`, `testing.py`, `utils.py`; the
  first of the two also changes `decorators.py`). Largest source-file overlap 0.4 (`mutually-exclusive-group` and `usage-error-hints`, which both change `core.py`), largest interface-vocabulary similarity 0.11. The pairwise mechanic check judged all ten pairs different
  (`diversity.pairs` in `run-summary.json`). The gate's decisions in this run: 13 structural rejections, 6 operator exclusions, 0 rejections by the novelty or the mechanic check, 13 candidates admitted to synthesis (5 built, 8 failed). The behaviour-level novelty check
  answered "no" for all five tasks. The mining name filter dropped 1 candidate (`did-you-mean-params`) and 1 reply was malformed.
* **Mutation testing.** 355 of 382 mutants killed (93 percent; r5: 299 of 306); no task reached the 150 cap. The
  drop comes from `usage-error-hints` alone (89 of 109). Strengthening (which runs before the fairness review) raised
  the kill count in two of the kept tasks (`synthesis.json`, `strengthening`: 87 to 90, 69 to 70);
  `runner-assert-helpers` stayed at 67 and `config-file-source` ended at 40 of 41. For `usage-error-hints`,
  strengthening was accepted against 97 of 109 killed before it; the issue-style review then had assertions in eleven tests loosened (two
  review rounds, no test removed), and the final score is 89 of 109. Strengthening was not re-run after the review's loosening
  (`docs/MANUAL_FIXES.md`). The 27 survivors, classified by the triage model call (not proven):
  * `usage-error-hints`: 20, all classified as real gaps: 11 change the text of the four validation `TypeError`
    messages (the description states the error type only, so no test may check the wording); 5 are in the
    bookkeeping that tracks the innermost command across nested groups (restoring it after a subcommand returns
    cleanly); 4 are in the EPIPE path (`_PacifyFlushWrapper` lines that the patch moves, which need a broken pipe to
    observe).
  * `config-file-source`: the string argument of `t.cast("dict[str, t.Any]", ...)` replaced by `''`: equivalent
    (`t.cast` ignores it at run time).
  * `mutually-exclusive-group`: deleting `del f.__click_exclusive__` leaves the declaration on the function, so a
    second command made from it gets the same sets: real gap, but the description does not state that case, which is
    why the review removed the assertion that caught it.
  * `path-extensions`: a `bool` mutant inside a `TypedDict` declaration (`total=False`) and `return False` to
    `return None` in a helper only used as a truth value: equivalent. Dropping `param, ctx` from `self.fail(...)` loses
    the option name in the CLI error message: real gap (no test checks the full CLI error line).
  * `runner-assert-helpers`: two survivors in argument checking of the new assertion helpers (a non-type passed as the
    expected exception): real gaps in an error path the contract barely states.
* **Discarded candidates** (replaced automatically; trace in `evidence/<candidate>/failure.txt`): `byte-size-type`,
  `duration-type`, `option-envvar-file`, `group-aliases` (the fairness review still found unpinned assertions after
  three revisions), `completion-cache-help` (the description still prescribed a regular expression), `runner-input-script`
  and `choice-prefix-match` (the reference solution did not converge in five rounds), and since round 5 `spinner-status`
  (a step-driven spinner status line; novelty "no"). `spinner-status` was rejected by the deterministic exception-type
  check after the fairness review: it reported `raises exc` in `test_any_exception_fails` as an exception type the
  description never names. `exc` is most likely a variable passed to `pytest.raises`, not a type name, so this looks
  like a false positive of `lint.unpinned_exception_types` (it reads any name given to `raises`). Found in round 5 and
  not fixed: the synthesis stage was kept unchanged in round 5 so that the four kept tasks rebuild exactly. The queue
  ran out once and the pipeline mined 16 more candidates.
* **Solver evidence** (section 1; `evidence/agent-runs/`). Claude Code with Claude Sonnet 5.5, one attempt per task:
  reward 1.0 for all five current tasks, no feature or regression test failed. `mutually-exclusive-group` and
  `path-extensions` were run on the r4 tests (0.25 and 0.15 USD); `runner-assert-helpers` on r3, whose task folder is
  byte-identical (0.14); `config-file-source` on r5 (0.12 USD, 0.6 USD cap); `usage-error-hints` on r6 (0.37 USD,
  0.6 USD cap, 41 of 41 feature tests from the short issue-style description). Claude Code with the smaller Claude
  Haiku 5.5 (round 5 only, 0.25 USD cap): reward 1.0 for the four kept tasks (0.02 to 0.04 USD each) and for the
  replaced `help-sections`; it was not scored on `usage-error-hints` (a run was stopped before verification, see
  `docs/MANUAL_FIXES.md`). Where both models were run, the tasks do not separate them. `mutually-exclusive-group`
  needed Harbor's `--agent-setup-timeout-multiplier 3` (installing Claude Code in the container had exceeded the
  360-second setup limit three times on the r3 set, with no model call). On the r2 set the agent scored 0.971 on that
  task, failing exactly the assertion that the review had asked to drop and that r4 no longer ships.
* **Model usage.** This run (r6): 8 live calls (gate checks) and 186 recorded answers reused, 0 replay fallbacks, 0.08 USD, 0.03 M input and 0.003 M output tokens. Before it, in the same clone, the three `tfactory build` attempts at
  `usage-error-hints` made 37 live calls for 2.19 USD (1.37 and 0.55 for the two rejected attempts, 0.27 for
  the one that passed), and the solver runs of round 6 cost 0.40 USD (0.37 Sonnet, 0.03 for the stopped Haiku run).
  Round 6 in all: 2.67 USD; both ledgers together now hold 39.67 USD. The r5 run: 28 live calls and 161 recorded answers reused, 0 replay fallbacks, 1.01 USD (0.74
  for the failed `spinner-status`, 0.27 for `config-file-source`), 0.28 M input and 0.05 M output tokens. The r4 run:
  1 live call and 179 recorded answers, 0.02 USD. Up to the end of round 4, the whole development (all rounds, trials, stopped attempts, see
  `docs/MANUAL_FIXES.md`): 529 calls, 10.05 M input and 1.35 M output tokens, 33.62 USD
  (`evidence/llm_ledger.jsonl`), plus 2.10 USD for all solver runs (1.03 on r2, 0.55 on r3, 0.52 on r4; Claude Code's
  own cost figure, recorded in `evidence/solver_ledger.jsonl`), 35.72 USD in all. The overall cap is now 65 USD
  (`TFACTORY_BUDGET_USD`) and counts both ledgers; the generation run itself was held to 50 USD, as it was before the cap
  was raised on 2026-12-05.
* **Earlier task sets.** The previous sets (tags `tasks-click-8.5.1`, commit `bda51b3`; `tasks-click-8.5.1-r2`,
  commit `1a26093`; `tasks-click-8.5.1-r3`, commit `8f0f1ce`; `tasks-click-8.5.1-r4`, commit `5eda65e`, which still
  holds `prompt-choice-menu` and its evidence; `tasks-click-8.5.1-r5`, commit `efe01d4`, which still holds
  `help-sections` and its evidence) stay in git history with their evidence. The first one
  had two tasks with the same mechanic (help-output grouping), which the current gate rejects. r2 and r3 shipped tests
  with assertions the fairness review had dropped.

### Repeatability checks

**Current set (r6).** The strict fresh-clone check in the container (`scripts/verify-fresh-clone.ps1 -Docker`, which repeats the committed run options) ran PASS in 48 minutes on a clone of `5086366` (tag `tasks-click-8.5.1-r6`): five tasks built, nop 0.0 and oracle 1.0, 0 live calls, 0 replay fallbacks, task folders byte-identical, the same 194 model requests in the same order (194 exact cache hits); result in `evidence/replay-check/verify-container-windows.json`. The commit after the tagged one adds only this result and document text.

**Previous set (r5).** One strict fresh-clone check at commit `efe01d4` (the commit tagged `tasks-click-8.5.1-r5`):
`scripts/verify-fresh-clone.ps1 -Docker` (`scripts/docker-run.ps1 all --exclude prompt-choice-menu`) on the same
Windows 11 machine, no API key: PASS in 40.2 minutes, 189 of 189 requests replayed exactly, task folders
byte-identical (`evidence/replay-check/verify-container-windows-r5.json`, relabelled in round 6).

Live repeatability: the r5 and r6 runs were `auto` runs with a key in a clone outside the working repository: they
reused the recorded answers where the requests were unchanged and called the model where they were new (r5: 28 calls,
1.01 USD, 65 minutes natively; r6: 8 calls, 0.08 USD, 46 minutes in the container, after the new task's
own calls had been made by `tfactory build`). A complete from-scratch live run (empty cache, every request live) has
never been done: its cost, estimated from the recorded requests at 9.5 to 9.8 USD, was above the spending limit in
round 5, and in round 6 there was no time for it (about 1 hour 45 minutes plus the replay). So what is shown is exact
replay plus partial live runs, not an independent second generation. Of the candidates the gate admitted, 5 were built and 8 failed in every round since r4 (the same 8 in r5 and r6; 5 of them in the fairness loop).

**Linux check (GitHub Actions).** The workflow `.github/workflows/verify-fresh-clone.yml` (ubuntu-latest, no secrets, native
mode of `scripts/verify-fresh-clone.sh`, click's `origin/main` pinned to `08b803cf`, uploads the JSON result) ran on the
push of commit `08224f8` (run 47677496449, 6 December 2026, 23 minutes) and concluded success. The script exits 0 only
when its result is PASS (five tasks built, nop 0.0 and oracle 1.0, zero live calls and zero replay fallbacks, byte-identical
task folders, the same request sequence). The run's result files are copied unchanged into
`evidence/replay-check/verify-native-linux.json` and `.log`: five of five tasks built, nop 0.0 and oracle 1.0, 0 live calls,
194 recorded model requests, 194 replayed, 194 exact cache hits, 0 replay fallbacks, no changed task file, on
`Linux 7.0.0-1020-azure x86_64; linux/amd64 Docker 29.4.2` with Python 3.12.16. This is one run on one runner: the `--docker`
mode on Linux and macOS were not tried.

**Previous set (r4).** Three fresh-clone checks of the r4 set, one after another on the Windows 11 machine that produced the
tasks (Docker Desktop, WSL2), each a new clone of commit `94c4ac8` (the r4 tasks, recorded answers and generator of the
tagged commit `5eda65e`, plus the r4 solver and validation evidence), in strict replay with no API key
(`evidence/replay-check/`, files labelled `-r4`, relabelled in round 5; `verify-*.json` and logs are written by the
scripts; the two `-windows-r4` files written by PowerShell start with a byte-order mark):

| Script and mode | Clone of | Result | Minutes |
|---|---|---|---|
| `scripts/verify-fresh-clone.ps1` (native venv, Python 3.14) | `94c4ac8` | PASS | 62.8 |
| `scripts/verify-fresh-clone.ps1 -Docker` (`scripts/docker-run.ps1 all`, pipeline in its container) | `94c4ac8` | PASS | 41.9 |
| `scripts/verify-fresh-clone.sh --docker` (`scripts/docker-run.sh all`) under Git Bash on the same Windows host | `94c4ac8` | PASS | 42.0 |

In all three: five tasks built, nop 0.0 and oracle 1.0 for each, 0 live calls, 0 replay fallbacks, the five task folders
byte-identical to the committed ones, and the same 180 model requests in the same order as the recorded run (180
exact cache hits). The two container runs also reproduced the committed test lists, offline results and mutation
results; the native run reported them as changed, and those files differ from the committed ones only in line endings
(Windows CRLF; no content change with `git diff --ignore-cr-at-eol`). No native Linux or macOS host was used; the bash
script ran under Git Bash, not on Linux.

Earlier sets (files labelled `-r3` and `-r2` in `evidence/replay-check/`, described in its README): the r3 set passed
the same three checks (62, 41.7 and 39.6 minutes), after one Git Bash attempt that failed before the pipeline started
because `scripts/docker-run.sh` gave `docker build` a path the Windows Docker client cannot open (fixed in `33f3fda`);
the r3 native log is incomplete because a file watcher held it open, and its full console output is kept. A native
attempt on the r2 set did not finish: the host ran out of virtual memory (Windows error 1455) and the run then stopped
on a missing recorded answer.

## 10. Reuse on another repository

The organizers' explainer session asked for a factory that can switch repositories, not a pipeline fixed to one. Nothing
in the prompts or stages names click (`tests/test_determinism.py` checks this). Everything the prompts need is read
from the repository at the commit: package, public API outline, test modules, docs and changelog (`tfactory/repo.py`).

**Trial (2026-12-08, `evidence/reuse-check/`).** The unchanged pipeline ran `prepare` and `mine` on `tkem/cachetools`
`v8.0.5`, a pure-Python caching library from another organization.
* `prepare` built the verifier image from the same template and ran the existing suite three times: 500 tests passed
  every time, none unstable.
* `mine` made one model call (0.07 USD). The model divided the library into ten feature areas of its own and proposed
  eight features, each in a different area. The upstream filter kept all eight.
* A strict replay of `mine` gave identical candidates with no live call.

Two candidates were then built end to end with `tfactory build`. In both, these stages ran unchanged on cachetools:
* the contract and the hidden tests;
* a reference solution repaired in Docker until every test passed (3 and 2 rounds);
* mutation-guided test strengthening (30 of 34 and 42 of 47 mutants killed before strengthening).

Both were then rejected by the pipeline's own description checks and replaced, not edited by hand:
* `ttl-refresh-on-access`: the fairness review found an assertion the description did not pin.
* `keys-ignorekey`: the spec-style lint found implementation detail in the description.

The trial stopped there. Packaging and the nop/oracle runs were never reached on cachetools, so no cachetools task
exists. The click run discarded eight candidates on its way to five tasks, most at the same review, so two rejections
are within the pipeline's normal yield. The trial cost 1.45 USD in 30 calls, recorded in its own ledger. It is not
part of the submitted task set, which comes only from click, as the guide requires.

**Assumptions about a repository.**
* **Python-specific parts:** the task image (`python:3.12-slim`, `pip install -e .`, pinned pytest), test outcomes
  from a pytest plugin, AST-based mutation operators, and a `src/` or top-level package with tests under `tests/`.
* **zod and jsoncpp:** the other two starter repositories (TypeScript with vitest, C++ with ctest) would need a runner
  adapter. That means a Dockerfile template, outcome capture, grading and mutation operators for that language. No
  such adapter has been built.
