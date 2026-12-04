# Technical explanation

This document covers what the organizers ask for in the technical explanation: design decisions, assumptions, reused
components, model choices and the variation strategy, and it declares every tool and model used. The organizer guide
(`docs/inputs/organizer-guide.pdf`) is the source of truth; `docs/REQUIREMENTS.md` maps each of its requirements to the
code that meets it.

## 1. Tools and models declared

| Item | Version / identifier | Used for |
|---|---|---|
| Claude Sonnet 5.5 (Anthropic API) | `claude-sonnet-5-5`, via the `anthropic` Python SDK | the pipeline's only generative model: candidate mining, ranking, the selection gate's novelty and mechanic checks, interface contracts, tests, reference patches, patch review, task descriptions, fairness review, mutant triage |
| Claude Code (CLI, installed by Harbor in the task container) with Claude Sonnet 5.5 | Harbor agent `claude-code`, model `anthropic/claude-sonnet-5-5` | the solver agent run on finished tasks for evidence (`tfactory agent-run`, `evidence/agent-runs/`); not part of task generation |
| Claude Code (desktop app) with Claude Sonnet 5.5 and Claude Opus 5.5 | n/a | used by the team to write the pipeline's source code and these documents, and (Opus) as an independent review agent that scored the submission against the guide's criteria; not part of the pipeline at run time |
| ffmpeg | 9.0.1 | screen-recording and assembling the walkthrough video (`demo-video/tools/`); not part of the pipeline |
| Harbor | 0.25.0 | `harbor lint`, the `nop` / `oracle` validation runs, the solver agent runs |
| Docker Desktop (WSL2 backend) | engine running locally | task environments, verifier images, every test and mutation run |
| Python | 3.12 inside the task images (`python:3.12-slim`); 3.11+ for the pipeline (developed on 3.14) | |
| pytest | 8.4.1, pinned in the task images; also the pipeline's own unit tests | test runner |
| Git | any recent | reading the starter repository, producing real `git diff` patches |
| Starter repository | pallets/click 8.5.1, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause | the code base the tasks are built on |

The pipeline itself uses no other model. No image, video or voice generation is used anywhere (the video has captions, no
voice). No server-side model fallback is configured: every call is made to the model named above. The prohibited stacks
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
   fairness review is still model judgement: the solver runs in section 9 show what it missed.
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
  pass before the change (guards for unchanged behaviour) go to `pass_to_pass`.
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
* Feature ideas, contracts, tests, patches, gate verdicts and survivor triage come from one model family. The
  deterministic checks around them (execution in containers, regression suite, nop/oracle, lints, structural gate rules,
  mutation scores) are what we rely on, not the model's judgement alone.
* Survivor classification is model judgement and is not proven.
* Difficulty labels (easy / medium / hard) are assigned by the mining model and not measured. The one-attempt solver
  runs (section 9) did not separate them: the agent fully solved the two easy and two medium tasks, and scored 0.971 on
  the hard one in the previous set.
* The behaviour-level novelty check and the fairness review are model judgements. The novelty check may answer
  "partly" (the library offers a related but not the same behaviour); "partly" is admitted, only "yes" rejects.
* Everything was run on one Windows 11 machine with Docker Desktop (WSL2). The task, verifier and agent containers are
  Linux. The pipeline was run natively on Windows and, for the fresh-clone checks, in its own Linux container
  (section 9). The bash scripts were run only under Git Bash on that Windows host; a native Linux or macOS host has
  not been tried.
* Manual fixes: see `docs/MANUAL_FIXES.md`.

## 9. Results of the committed run

Starting commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (click 8.5.1). The five tasks come from one
`tfactory prepare` + `tfactory run --count 5` with the round-3 generator (git commit `95b6b28`), in `auto` mode: recorded
model answers were reused where a request was unchanged and new calls were made where it changed. 5 of 5 built in 76
minutes (tasks in commit `8f0f1ce`, tag `tasks-click-8.5.1-r3`). Every figure below is read from `evidence/`
(`run-summary.json`, `<task>/*.json`, `stages/selection.json`) and is also in `report/index.html`.

| Task | Area / change kind / difficulty | Source files changed (lines) | f2p / p2p | nop / oracle | Mutants killed (eligible) | Survivors (triage) | Solver rounds | Description chars | Assertions dropped |
|---|---|---|---|---|---|---|---|---|---|
| mutually-exclusive-group | option behaviour / new decorator / hard | `core.py`, `decorators.py`, `__init__.py` (121) | 35 / 2435 | 0.0 / 1.0 | 90 of 90 (90) | none | 3 | 5,811 | 1 |
| help-sections | help rendering / rendering / medium | `core.py` (34) | 21 / 2437 | 0.0 / 1.0 | 33 of 33 (33) | none | 2 | 3,971 | 0 |
| path-extensions | parameter types / parsing rule / easy | `types.py` (81) | 50 / 2435 | 0.0 / 1.0 | 70 of 73 (73) | 2 equivalent, 1 real gap | 1 | 4,079 | 7 |
| runner-assert-helpers | testing support / testing support / easy | `testing.py` (106) | 36 / 2435 | 0.0 / 1.0 | 67 of 69 (69) | 2 real gaps | 1 | 4,256 | 0 |
| prompt-choice-menu | interactive prompts / new function / medium | `termui.py`, `__init__.py` (71) | 33 / 2435 | 0.0 / 1.0 | 64 of 64 (64) | none | 5 | 4,497 | 3 |

(Source lines are added plus removed lines in the package, without docs and changelog. "f2p / p2p" are the
`fail_to_pass` and `pass_to_pass` test counts. Difficulty labels are the mining model's, not measured.)

* **What changed against the previous set (tag `tasks-click-8.5.1-r2`).** `group-aliases` is gone: the new check
  dropped its two tests that expected an `AssertionError` the description never named (the ones the solver agent had
  failed), and the fairness review then found further unpinned assertions (exact help-column padding) in three rounds,
  so the pipeline rejected it and built `help-sections` instead (`Option(help_section=...)` groups options under
  headings in `--help`). The other four tasks were rebuilt from recorded answers: their descriptions, tests and
  reference solutions are unchanged. All five now carry the hardened `tests/test.sh` (section 4) and a `task.toml`
  description taken from `instruction.md`.
* **Validation.** `harbor lint` clean, nop 0.0 and oracle 1.0 for all five during the run; every feature test also
  passes with Docker networking disabled (`evidence/<task>/offline.json`). After the
  tasks were committed, the organizers' two commands were run again on the committed folders, one at a time, into a
  fresh output folder (`scripts/validate-committed.sh`; `evidence/final-check/summary.json` and `validate.log`): nop 0.0
  and oracle 1.0 for all five.
* **Variation.** Five feature areas, five change kinds; three tasks extend three different existing classes
  (`Command`, `Path`, `Result`) and two add new public API (a decorator and a prompt function); one hard, two medium,
  two easy (model-assigned); 34 to 121 source lines, one task spanning three modules. Largest source-file overlap 0.4
  (`mutually-exclusive-group` and `help-sections` both change `core.py`), largest interface-vocabulary similarity
  0.11. The pairwise mechanic check judged all ten pairs different (`diversity.pairs` in `run-summary.json`). The
  gate's decisions in this run: 15 structural rejections, 0 rejections by the novelty or the mechanic check, 12
  candidates admitted to synthesis (5 built, 7 failed). The behaviour-level novelty check answered "partly" for
  `prompt-choice-menu` (`click.prompt` with a `Choice` type already accepts a name; there is no numbered menu) and
  "no" for the other four. The mining name filter dropped 1 candidate (`did-you-mean-params`) and 1 reply was malformed.
* **Mutation testing.** 324 of 329 mutants killed; no task reached the 150 cap; all 14 operators had eligible sites.
  Strengthening raised the kill count in three tasks (`synthesis.json`, `strengthening`: 87 to 90, 69 to 70, 63 to
  64); `runner-assert-helpers` stayed at 67, and `help-sections` had no survivors to strengthen against. The five
  survivors, classified by the triage model call (not proven):
  * `path-extensions`: a `bool` mutant inside a `TypedDict` declaration (`total=False`) and `return False` to
    `return None` in a helper only used as a truth value: equivalent. Dropping `param, ctx` from `self.fail(...)` loses
    the option name in the CLI error message: real gap (no test checks the full CLI error line).
  * `runner-assert-helpers`: two survivors in argument checking of the new assertion helpers (a non-type passed as the
    expected exception): real gaps in an error path the contract barely states.
* **Discarded candidates** (replaced automatically; trace in `evidence/<candidate>/failure.txt`): `byte-size-type`,
  `duration-type`, `option-envvar-file`, `group-aliases` (the fairness review still found unpinned assertions after
  three revisions), `completion-cache-help` (the description still prescribed a regular expression), `runner-input-script`
  and `choice-prefix-match` (the reference solution did not converge in five rounds). The queue ran out once and the
  pipeline mined 16 more candidates.
* **Solver evidence** (section 1; `evidence/agent-runs/`). Claude Code with Claude Sonnet 5.5, one attempt per task, on
  the committed tasks: reward 1.0 for `help-sections`, `path-extensions`, `runner-assert-helpers` and
  `prompt-choice-menu` (0.55 USD in total). `mutually-exclusive-group` has no result for this set: three attempts
  stopped in Harbor's agent setup (installing Claude Code in the container took longer than its 360-second limit; no
  model call). Its description and tests are unchanged from the previous set, where the same agent scored 0.971: one
  test expects a second `@command` on the same function to get no declarations, which the description leaves open.
  That under-specified value is not caught by the deterministic checks and is still in the task. In the previous set
  the agent also failed two `group-aliases` tests that expected an unnamed `AssertionError`; the new check removes that
  kind of assertion.
* **Model usage.** This run: 57 live calls and 122 recorded answers reused, 0 replay fallbacks, 3.18 USD, 0.91 M input
  and 0.14 M output tokens. Whole development (all rounds, trials, stopped attempts, see `docs/MANUAL_FIXES.md`):
  528 calls, 10.04 M input and 1.35 M output tokens, 33.60 USD of the 50 USD cap (`evidence/llm_ledger.jsonl`),
  plus 1.58 USD for all solver runs (1.03 on the previous set, 0.55 on this one) (not in the ledger; Claude Code's own cost figure).
* **Earlier task sets.** The previous sets (tags `tasks-click-8.5.1`, commit `bda51b3`, and `tasks-click-8.5.1-r2`,
  commit `1a26093`) stay in git history with their evidence. The first one had two tasks with the same mechanic
  (help-output grouping), which the current gate rejects.

### Repeatability checks

Three fresh-clone checks of this task set, one after another on the Windows 11 machine that produced the tasks (Docker
Desktop, WSL2), each a new clone of the committed HEAD, in strict replay with no API key
(`evidence/replay-check/`, `verify-*.json` and logs written by the scripts):

| Script and mode | Clone of | Result | Minutes |
|---|---|---|---|
| `scripts/verify-fresh-clone.ps1` (native venv, Python 3.14) | `a7f729c` | PASS | 62 |
| `scripts/verify-fresh-clone.ps1 -Docker` (`scripts/docker-run.ps1 all`, pipeline in its container) | `a7f729c` | PASS | 41.7 |
| `scripts/verify-fresh-clone.sh --docker` (`scripts/docker-run.sh all`) under Git Bash on the same Windows host | `33f3fda` | PASS | 39.6 |

In all three: five tasks built, nop 0.0 and oracle 1.0 for each, 0 live calls, 0 replay fallbacks, the five task folders
byte-identical to the committed ones, and the same 179 model requests in the same order as the recorded run (179
exact cache hits). The two container runs also reproduced the committed test lists, offline results and mutation
results; the native run reported them as changed, and those files differ from the committed ones only in line endings
(Windows CRLF; no content change with `git diff --ignore-cr-at-eol`). `a7f729c` and `33f3fda` hold the same tasks,
recorded answers and generator as the tagged commit `8f0f1ce`; `33f3fda` only adds the replay evidence and the fix below.

* The native run's own log (`verify-native-windows.log`) stops after three lines: a file watcher used to follow the run
  held the log open, so the script could not append to it. The script's full console output is kept as
  `verify-native-windows.console.txt` (it includes the resulting PowerShell write errors).
* The first Git Bash run failed before the pipeline started (`verify-docker-mingw64-failed-build-context.*`):
  `scripts/docker-run.sh` handed `docker build` a `/c/...` path, which the Windows Docker client cannot open with Git
  Bash's path conversion turned off. The script now builds from a relative context; the second run is the PASS above.
  The check values in that failed result file are read from the committed evidence (the pipeline never ran); only
  its FAIL and exit code describe the run.
* No native Linux or macOS host was used; the bash script ran under Git Bash, not on Linux.

An earlier fresh-clone replay attempt on the previous task set (round 2) did not finish: the host ran out of virtual
memory (Windows error 1455) and the run then stopped on a missing recorded answer. Its log is kept as
`evidence/replay-check/verify-native-windows-r2-failed.log`.
