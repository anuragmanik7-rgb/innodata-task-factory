# Innodata AI Hackathon — Track 1: Coding Task Factory

**Source of truth: `docs/inputs/organizer-guide.pdf`** (identical text to the organizers' Google Doc, saved as `docs/inputs/organizer-guide-*.txt`). Do not add, assume or "improve" requirements beyond it. Every requirement is traced in `docs/REQUIREMENTS.md`. Anything that is OUR design choice (not in the guide) must be labelled as such there and in the technical doc. `docs/internal/PLAN.md` is an older planning note that contains extras not in the guide; where it conflicts with the guide, the guide wins.

## Rules taken verbatim from the guide

- Build an **automated pipeline**, not hand-crafted tasks. Input: a **local clone** of ONE of: `pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`, at a chosen starting commit.
- **Not permitted: arbitrary repositories or projects built in Django, Flask, FastAPI, React, Java, or Kotlin.** Use none of them anywhere (pipeline, report, demo).
- Tasks = new feature development or changes to existing behaviour. **Bug-fix tasks out of scope.** Never start from a modified repo. Every task starts from a real commit where all existing tests pass.
- **5 distinct, substantively different tasks** from the single repository; differ in behaviour, rules or interactions; rewording/renaming is not variation.
- Start commit: real, recent, stable (release tag ideal); repo builds and passes its test suite; **full 40-character hash in `task.toml` `base_commit`**. **Generated features must not exist upstream.**
- Pipeline may be any language (Python suggested), but every generated task runs with the chosen repo's own language, dependencies and test runner (click: `pip install -e .` and `pytest`).
- Harbor **0.25.x** (`pip install "harbor==0.25.*"`), Docker running, Git installed, model API keys in environment variables, within event usage limits.
- Task folder = exactly: `instruction.md` (only file the evaluated AI sees), `solution/` (reference implementation as a code patch), `tests/` (new feature tests, existing regression test list, test runners; SWE-bench-style `tests/fail_to_pass.json` and `tests/pass_to_pass.json`), `environment/` (Dockerfile building the repo at the recorded commit), `task.toml` (repository details, base commit, licensing).
- Validation matrix (what judges run):
  - `harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y` -> expected reward **0.0** (feature tests fail, regression tests pass)
  - `harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y` -> expected reward **1.0**
  - Reward: any regression fails -> 0.0; all feature tests pass -> 1.0; otherwise share of feature tests passing. null = environmental crash.
- Out of scope: tasks that create/exploit vulnerabilities, malicious code, or tests needing external network access or real credentials. Security features OK if standard feature development.
- Declare ALL tools and models used in the technical documentation.

## Deliverables (5) and judging (3)

Deliverables: runnable source + complete setup/run instructions · sample task packages tagged to starting commits · validation evidence (test logs, execution metrics, failure cases, documented manual fixes; **mutation testing strongly recommended**) · technical explanation (design decisions, core assumptions, reused components, model choices, task variation strategies) · end-to-end walkthrough demo video.

Judging: (1) Implementation & Repeatability — judges run in a standardized Docker env; **automated pipeline reliability takes precedence over manual output corrections**. (2) Validity & Validation Evidence — strict adherence to the validation matrix and test suite integrity. (3) Task Quality & Novelty — feature realisticness, requirement clarity, meaningful variation.

## Working agreement

- Optimise only for the three judging criteria above. No extra gates or features that the guide does not call for unless they directly serve those criteria; label them "our choice" if added.
- No hand-edited task outputs; fix the generator and re-run. Any unavoidable manual fix must be documented (the guide asks for "documented manual fixes").
- Do not state dates/deadlines/limits that are not in `docs/inputs/`. The guide only gives: finalists present live on December 20; teams of 1-4.
- Keep evidence under `evidence/`; keep `docs/TECHNICAL.md` current.
