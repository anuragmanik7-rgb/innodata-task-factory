# Requirements traceability

Every line cites the organizers' guide (`docs/inputs/organizer-guide.pdf`). Status: `todo` / `done`. "Our choice" items are NOT in the guide and are listed separately.

## A. Hard requirements (from the guide)

| # | Requirement (guide wording, condensed) | Implemented by | Status |
|---|---|---|---|
| A1 | Automated pipeline that reads a repo and produces feature-development task packages (not hand-crafted) | `tfactory` CLI | todo |
| A2 | Runs on a local clone of one of click / zod / jsoncpp at a chosen commit | `prepare` stage (click) | todo |
| A3 | Forbidden: projects built in Django, Flask, FastAPI, React, Java, Kotlin | pure Python CLI + static HTML report | todo |
| A4 | New feature or behaviour change only; no bug fixes; never a modified repo | selection prompt + manual review of contract | todo |
| A5 | Start at real commit where build + all existing tests pass | `prepare` runs suite in Docker | todo |
| A6 | 40-char hash in `task.toml` `base_commit` | package stage | todo |
| A7 | Feature must not exist upstream | check against upstream history/docs | todo |
| A8 | 5 distinct tasks (behaviour/rules/interactions differ) | `select` stage | todo |
| A9 | Tasks run with repo's own language, deps, test runner (`pip install -e .`, `pytest`) | Dockerfile + `tests/test.sh` | todo |
| A10 | Harbor 0.25.x; Docker; Git; keys in env vars | setup docs | partial (Harbor 0.25.0 installed; Docker NOT yet) |
| A11 | Folder: `instruction.md`, `solution/`, `tests/` (+`fail_to_pass.json`, `pass_to_pass.json`), `environment/Dockerfile`, `task.toml` (repo details, base commit, licensing) | package stage | todo |
| A12 | `instruction.md` is the only file the evaluated AI sees | no test/solution leakage | todo |
| A13 | `nop` run → reward 0.0 (exact judge command) | validate stage | todo |
| A14 | `oracle` run → reward 1.0 (exact judge command) | validate stage | todo |
| A15 | Reward: regression fail → 0.0; all feature pass → 1.0; else share | `tests/test.sh` | todo |
| A16 | No tests needing external network or real credentials; no vulnerability/malware tasks | test review | todo |
| A17 | Declare all tools/models in technical documentation | `docs/TECHNICAL.md` | todo |

## B. Deliverables (guide)

| # | Deliverable | Status |
|---|---|---|
| B1 | Runnable source with complete setup + execution instructions | todo |
| B2 | Sample task packages tagged to starting commit(s) | todo |
| B3 | Validation evidence: test logs, execution metrics, failure cases, documented manual fixes | todo |
| B4 | Mutation testing (strongly recommended): tests detect deliberately broken implementations | todo |
| B5 | Technical explanation: design decisions, assumptions, reused components, model choices, variation strategy | todo |
| B6 | Walkthrough video of pipeline end-to-end | todo |

## C. Judging criteria → what we show

1. **Implementation & Repeatability**: one-command run in a standard Docker env; automation over manual fixes.
2. **Validity & Evidence**: nop = 0.0 and oracle = 1.0 for all 5 tasks, with logs; test-suite integrity (B4).
3. **Quality & Novelty**: realistic features, clear `instruction.md`, 5 meaningfully different behaviours.

## D. Our choices (NOT in the guide — keep only if they serve C)

- Python pipeline, repo = `pallets/click` (guide allows any of the three).
- LLM response caching so judges can re-run without our key.
- Repeat runs to check test stability.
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
