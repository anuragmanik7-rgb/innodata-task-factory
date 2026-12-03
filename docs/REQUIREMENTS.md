# Requirements traceability

Every line cites the organizers' guide (`docs/inputs/organizer-guide.pdf`). Status: `todo` / `done`. "Our choice" items are NOT in the guide and are listed separately.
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
| A7 | Feature must not exist upstream | `mine` novelty filter: base tree, `origin/main`, `git log -S` over the later commits | done |
| A8 | 5 distinct tasks (behaviour/rules/interactions differ) | `select` diversity gate; 5 distinct areas, max file overlap 0.5, max vocabulary similarity 0.3 (gate limit 0.35) | done |
| A9 | Tasks run with repo's own language, deps, test runner (`pip install -e .`, `pytest`) | task Dockerfile + `tests/test.sh` | done |
| A10 | Harbor 0.25.x; Docker; Git; keys in env vars | Harbor 0.25.0, Docker Desktop (WSL2), key only in `.env`/environment (`README.md`) | done |
| A11 | Folder: `instruction.md`, `solution/`, `tests/` (+`fail_to_pass.json`, `pass_to_pass.json`), `environment/Dockerfile`, `task.toml` (repo details, base commit, licensing) | package stage (`harbor lint`, our own extra check, is also clean for all five) | done |
| A12 | `instruction.md` is the only file the evaluated AI sees | feature tests live only in the verifier image; instruction checked for test/function names and diffs | done |
| A13 | `nop` run -> reward 0.0 (exact judge command) | validate stage; `evidence/<task>/nop-*` | done |
| A14 | `oracle` run -> reward 1.0 (exact judge command) | validate stage; `evidence/<task>/oracle-*` | done |
| A15 | Reward: regression fail -> 0.0; all feature pass -> 1.0; else share | `tests/grade.py` called by `tests/test.sh` | done |
| A16 | No tests needing external network or real credentials; no vulnerability/malware tasks | feature tests re-run with Docker networking disabled (`evidence/<task>/offline.json`) | done |
| A17 | Declare all tools/models in technical documentation | `docs/TECHNICAL.md`, section 1 | done |

## B. Deliverables (guide)

| # | Deliverable | Status |
|---|---|---|
| B1 | Runnable source with complete setup + execution instructions | done (`README.md`); all five tasks replayed from a fresh clone without a key, identical output (`evidence/replay-check/`) |
| B2 | Sample task packages tagged to starting commit(s) | `tasks/click-cf19179/` (five tasks); git tag `tasks-click-8.5.1` |
| B3 | Validation evidence: test logs, execution metrics, failure cases, documented manual fixes | done (`evidence/`, `report/index.html`, `docs/MANUAL_FIXES.md`) |
| B4 | Mutation testing (strongly recommended): tests detect deliberately broken implementations | done (`evidence/<task>/mutation.json`; 9 to 35 mutants per task (cap 40, not reached), 88 to 100 percent killed; the six survivors are discussed in `docs/TECHNICAL.md` section 9, classified by reading, not proven) |
| B5 | Technical explanation: design decisions, assumptions, reused components, model choices, variation strategy | done (`docs/TECHNICAL.md`) |
| B6 | Walkthrough video of pipeline end-to-end | done: `demo-video/final/tfactory-walkthrough.mp4` (7.4 min, captions in the `.srt`; recorded from a scripted session by `demo-video/tools/record-demo.ps1`, long commands time-lapsed; shot list in `docs/DEMO_SCRIPT.md`) |

## C. Judging criteria -> what we show

1. **Implementation & Repeatability**: judges run the pipeline in a standardized Docker environment; automation over manual fixes. The pipeline runs on the host, or inside its own container (`Dockerfile`, `scripts/docker-run.*`) that starts the task and test containers on the host's Docker daemon. The full container run was reproduced from a fresh clone in replay mode (`evidence/container-check/`); the host was Windows with Docker Desktop, and a native Linux or macOS host has not been tried.
2. **Validity & Evidence**: nop = 0.0 and oracle = 1.0 for all 5 tasks, with logs; test-suite integrity (B4).
3. **Quality & Novelty**: realistic features, clear `instruction.md`, 5 meaningfully different behaviours.

## D. Our choices (NOT in the guide — keep only if they serve C)

- Python pipeline, repo = `pallets/click` (guide allows any of the three).
- LLM response caching so judges can re-run without our key.
- Repeat runs to check test stability.
- Offline re-run of the feature tests (`--network none`) as evidence for A16.
- `harbor lint` on every task (the guide's validation matrix names only the nop and oracle runs).
- Optional extras from earlier plan (blind-solver check, `harbor check`): dropped unless time remains.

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
