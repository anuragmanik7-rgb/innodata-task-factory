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
after generation. Progress lines (`[tfactory m:ss] stage ...`) go to stderr; nothing in the evidence depends on them.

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
   still leaves assertions open is rejected. Dropped assertions are listed in `synthesis.json`.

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
   different change kind, a different extended class or function, source-file overlap at most 0.67 and interface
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
* Everything was run on one Windows 11 machine with Docker Desktop (WSL2). The Linux userland was exercised only inside
  containers on that machine (section 9); a native Linux or macOS host has not been tried.
* Manual fixes: see `docs/MANUAL_FIXES.md`.

## 9. Results of the final run

(filled in from the committed run's artifacts)
