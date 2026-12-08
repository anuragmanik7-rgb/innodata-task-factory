# Requirements traceability

Every line cites the organizers' guide (`docs/inputs/organizer-guide.pdf`). Status: `done` / `partly` / `todo`; `partly` says what is missing. "Our choice" items are NOT in the guide and are listed separately.
Evidence for each `done` line is in `evidence/` and `report/index.html` (figures: `docs/TECHNICAL.md`, section 9).

## A. Hard requirements (from the guide)

| # | Requirement (guide wording, condensed) | Implemented by | Status |
|---|---|---|---|
| A1 | Automated pipeline that reads a repo and produces feature-development task packages (not hand-crafted) | `tfactory run` (mine, select, synthesize, package, validate, mutate, report); no task file is edited by hand (`docs/MANUAL_FIXES.md`) | done |
| A2 | Runs on a local clone of one of click / zod / jsoncpp at a chosen commit | `prepare` stage (click 8.5.1, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) | done |
| A3 | Forbidden: projects built in Django, Flask, FastAPI, React, Java, Kotlin | pure Python CLI + static HTML report | done |
| A4 | New feature or behaviour change only; no bug fixes; never a modified repo | mining prompt restricts kinds to features; contract, fairness review and maintainer-style patch review; the base commit is read in a clean tree | done |
| A5 | Start at real commit where build + all existing tests pass | `prepare` runs the existing suite three times in Docker and aborts on any failure | done |
| A6 | 40-char hash in `task.toml` `base_commit` | package stage (under `[metadata]`, as Harbor 0.25.0 requires) | done |
| A7 | Feature must not exist upstream | `mine` name filter (base tree, `origin/main`, `git log -S` over later commits) and a behaviour-level check in the gate (model call over retrieved docs, changelog and source paragraphs) | partly: no new public name of the five exists upstream (deterministic), and the behaviour-level check answered "no" for all five (r6; in r4 it had answered "partly" for `prompt-choice-menu`, which r5 replaced). That check is model judgement, "partly" would still be admitted, and only the history in the local clone (origin/main at `08b803cf`) is searched. "Upstream" is read as click itself: third-party packages are not searched by the pipeline. A manual check (`docs/PRIOR_ART.md`) found two of the five features in third-party click extensions (cloup / click-option-group, click-extra), a partial equivalent for one, and none for two |
| A8 | 5 distinct tasks (behaviour/rules/interactions differ) | selection gate (`docs/TECHNICAL.md` section 6): different feature area, change kind and extended class; file and vocabulary limits; a pairwise model check of the abstract mechanic, recorded in `evidence/stages/selection.json` | done for the committed five (pairwise verdicts in section 9); the mechanic check is model judgement |
| A9 | Tasks run with repo's own language, deps, test runner (`pip install -e .`, `pytest`) | task Dockerfile + `tests/test.sh` | done |
| A10 | Harbor 0.25.x; Docker; Git; keys in env vars | Harbor 0.25.0, Docker Desktop (WSL2), key only in `.env`/environment (`README.md`) | done |
| A11 | Folder: `instruction.md`, `solution/`, `tests/` (+`fail_to_pass.json`, `pass_to_pass.json`), `environment/Dockerfile`, `task.toml` (repo details, base commit, licensing) | package stage (`harbor lint`, our own extra check, is also clean for all five) | done |
| A12 | `instruction.md` is the only file the evaluated AI sees | feature tests live only in the verifier image; instruction lint (test talk, placement, signature positions, formulas, import rules); fairness review (model) plus a deterministic check that every exception type a test expects is named in the description; the package is checked (by hash) to contain exactly the tests the last review accepted | done for isolation (the agent never sees the tests). partly for "the description alone suffices": the fairness review is model judgement. In the r2 and r3 sets a generator defect shipped assertions the review had dropped, and the solver failed exactly those; in r4 the agent passed all feature tests of all five tasks with one attempt each (`evidence/agent-runs/README.md`), which is evidence for this agent only. In r6 one description (`usage-error-hints`) is written in the opt-in issue style (shorter, fewer stated rules); its tests were loosened or removed until the review found nothing unpinned, and Claude Code with Sonnet 5.5 passed all 41 feature tests in its single attempt. The other four descriptions are the unchanged r5 ones, which state most of what the tests check |
| A13 | `nop` run -> reward 0.0 (exact judge command) | validate stage; `evidence/<task>/nop-*` | done |
| A14 | `oracle` run -> reward 1.0 (exact judge command) | validate stage; `evidence/<task>/oracle-*` | done |
| A15 | Reward: regression fail -> 0.0; all feature pass -> 1.0; else share | `tests/grade.py` called by `tests/test.sh` | done |
| A16 | No tests needing external network or real credentials; no vulnerability/malware tasks | feature tests re-run with Docker networking disabled (`evidence/<task>/offline.json`) | done |
| A17 | Declare all tools/models in technical documentation | `docs/TECHNICAL.md`, section 1 | done |

## B. Deliverables (guide)

| # | Deliverable | Status |
|---|---|---|
| B1 | Runnable source with complete setup + execution instructions | done (`README.md`); one-command strict replay check from a fresh clone (`scripts/verify-fresh-clone.*`). For the current task set (r6) the container check ran PASS in 48 minutes on a clone of `5086366` (tag `tasks-click-8.5.1-r6`): five tasks built, nop 0.0 and oracle 1.0, 0 live calls, 0 replay fallbacks, task folders byte-identical, the same 194 model requests in the same order (194 exact cache hits) (`evidence/replay-check/README.md`). It passed for the r5 set in the pipeline's container, and for r4 natively, in the container and via `docker-run.sh` under Git Bash, all on the Windows machine that produced the tasks; run once on Linux, natively on GitHub's `ubuntu-latest` runner (run 47677496449 on commit `08224f8`, 23 minutes, PASS, 194 of 194 recorded requests replayed, `evidence/replay-check/verify-native-linux.json`); not run on macOS (`docs/TECHNICAL.md` section 9, `evidence/replay-check/`) |
| B2 | Sample task packages tagged to starting commit(s) | done: `tasks/click-cf19179/` (five tasks, `base_commit` in each `task.toml`); git tag `tasks-click-8.5.1-r6` (commit `5086366`, in the history of `main`) (earlier sets keep the tags `tasks-click-8.5.1`, `-r2`, `-r3`, `-r4` and `-r5`) |
| B3 | Validation evidence: test logs, execution metrics, failure cases, documented manual fixes | done (`evidence/`, `report/index.html`, `docs/MANUAL_FIXES.md`); solver-agent runs in `evidence/agent-runs/` |
| B4 | Mutation testing (strongly recommended): tests detect deliberately broken implementations | done: 14 operators, cap 150 with stratified sampling, every survivor classified by a model call (not a proof); per task figures in `docs/TECHNICAL.md` section 9 |
| B5 | Technical explanation: design decisions, assumptions, reused components, model choices, variation strategy | done (`docs/TECHNICAL.md`) |
| B6 | Walkthrough video of pipeline end-to-end | partly: the videos exist and show every stage end-to-end: `demo-video/final/tfactory-walkthrough.mp4` (8.1 min, captions in `.srt`, no voice) and a 2-minute narrated cut (`demo-video/final/tfactory-walkthrough-2min.mp4`, 107 s, text in `demo-video/short/narration.txt`); both from the 13 scripted steps of `docs/DEMO_SCRIPT.md`, run on 2026-12-06 in a fresh clone of commit `954869a` (the r6 task set). Limits: the run shown is strict replay (recorded model answers, no API key, no live model call), long commands are time-lapsed, and the videos are not one live run of all five tasks: one task (`usage-error-hints`) is rebuilt on screen, the other steps print the committed run's evidence (`docs/DEMO_SCRIPT.md`, "What the video is, and what it is not"); the full run is `scripts/docker-run.ps1 all` |

## C. Judging criteria -> what we show

1. **Implementation & Repeatability**: judges run the pipeline in a standardized Docker environment; automation over manual fixes. The pipeline runs on the host or inside its own container (`Dockerfile`, `scripts/docker-run.*`). Strict replay (no fallback) from a fresh clone is checked by `scripts/verify-fresh-clone.*`; for the current task set (r6) the container check ran PASS in 48 minutes on a clone of `5086366` (194 of 194 recorded answers, 0 live calls; `evidence/replay-check/README.md`); for r5 it passed in the pipeline's container (40.2 minutes, 189 of 189 requests replayed exactly), and for r4 natively, in the pipeline's container (`docker-run.ps1 all`) and with `verify-fresh-clone.sh --docker` (`docker-run.sh all`) under Git Bash. The r6 set itself came from an `auto` run in a scratch clone (8 live calls, 0.08 USD, 5 of 5 built; the new task's own calls had been made just before by `tfactory build` in the same clone); a complete from-scratch live run (empty cache) was never done (estimated 9.5 to 9.8 USD) (earlier: one native attempt on the r2 set ran out of host memory, and one Git Bash attempt on r3 failed on a `docker-run.sh` path bug, since fixed); see `docs/TECHNICAL.md` section 9. All local runs were on one Windows 11 machine with Docker Desktop; the task containers and the pipeline's container are Linux; one strict replay also passed natively on GitHub's Linux runner (ubuntu-latest, run 47677496449 on commit `08224f8`, 194 of 194 requests, `evidence/replay-check/verify-native-linux.json`); no macOS host was tried.
2. **Validity & Evidence**: nop = 0.0 and oracle = 1.0 for all 5 tasks, with logs; test-suite integrity (B4).
3. **Quality & Novelty**: realistic features, clear `instruction.md`, 5 meaningfully different behaviours. Five feature areas and five change kinds, all ten pairs judged different by the gate's mechanic check (`docs/TECHNICAL.md` section 9). Stated limits: no task is shown to be hard for a current agent (Sonnet 5.5 solved all five in one attempt each); one of five descriptions reads like an issue, four like specifications; two of five features exist in third-party click extensions (`docs/PRIOR_ART.md`).

## D. Our choices (NOT in the guide — keep only if they serve C)

- Python pipeline, repo = `pallets/click` (guide allows any of the three).
- LLM response caching so judges can re-run without our key.
- Repeat runs to check test stability.
- Offline re-run of the feature tests (`--network none`) as evidence for A16.
- `harbor lint` on every task (the guide's validation matrix names only the nop and oracle runs).
- Solver evidence: a real agent (Claude Code with Claude Sonnet 5.5, and with Claude Haiku 5.5) run on the tasks through `harbor run` (`evidence/agent-runs/`).
- `tfactory run --exclude ID`: the operator can rule a candidate out before the gate; used in round 5 (one id) and round 6 (five more ids), recorded in `evidence/run-summary.json` (`options`).
- `tfactory run --issue-style ID`: the description of that candidate is written like an issue a user would open, and its tests are fitted to it; opt-in, used for one task in round 6 (`docs/TECHNICAL.md` section 3).
- `docs/PRIOR_ART.md`: a hand-checked note on third-party prior art for each task feature.
- `scripts/preflight.py` and `docs/PORTABILITY.md`: prerequisite check before the verify scripts, and per-OS steps.
- A prepared CI workflow (`.github/workflows/verify-fresh-clone.yml`) that runs the strict replay check on a Linux host (GitHub's ubuntu-latest); it ran once on commit `08224f8` and passed (run 47677496449, 23 minutes; `evidence/replay-check/verify-native-linux.json`).
- Selection gate model checks (behaviour-level novelty, pairwise mechanic) and model triage of surviving mutants.
- Strict replay with a fresh-clone check script.
- Reuse on a second repository (asked for in the organizers' explainer session, not in the written guide): the unchanged `prepare` and `mine` stages ran on `tkem/cachetools` `v8.0.5` (500 existing tests passed 3 times; 8 of 8 proposed features new upstream; 0.07 USD; replays with no key). Two full builds then ran contract, tests, Docker-repaired reference solution and mutation-guided strengthening unchanged, and were both rejected by the description checks, so no cachetools task was finished (1.45 USD in all); zod and jsoncpp would need a runner adapter that is not built (`evidence/reuse-check/README.md`, `docs/TECHNICAL.md` section 10).

## F. Consistency with our submitted idea (`Innodata _ IDEA SUBMISSION.pdf`)

Not organizer requirements, but we already told them this, so stay consistent:
- Python pipeline; Claude models/Claude Code; pytest + Harbor for evaluation -> matches our plan.
- "Command-line and web dashboard" for triggering/inspecting/reporting -> deliver a CLI plus a **static HTML** report (no Django/Flask/FastAPI/React).
- Idea text also mentions synthetic images / multimodal. That is Track 2 territory; the guide's Track 1 scope is repo feature tasks only, so we build only Track 1 and do not claim image generation.
- Idea says "validation test logs, technical documentation, live working prototype demonstration" -> maps to B3, B5, B6.
- Team name / problem statement / team leader fields in that template were blank; do not invent them.

## E. Not in the guide — do not claim

- Any submission deadline (the guide only says finalists present live on December 20). Confirm the submission deadline on the organizers' page.
- Specific `fail_to_pass.json` schema beyond "SWE-bench-style" (list of test IDs); verify against Harbor's own docs/examples.
