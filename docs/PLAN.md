# Innodata AI Hackathon — Track 1: Coding Task Factory — Build Plan

> **Historical plan, written before the build.** The pipeline as built differs from it (for example there is no bug-fix classifier, no 80 percent mutation threshold and no
> test-strengthening stage). `docs/TECHNICAL.md` describes what exists and `docs/REQUIREMENTS.md` maps the guide to it.

Deadline: **not stated in the organizer guide** (an earlier note of "6 Dec 2026, 11:55 PM IST" was never verified; confirm it on the organizers' page and submit with a buffer). The guide only says finalists present live on 20 Dec.
Plan written 2 Dec 2026. Build on the **laptop** with Claude Code, in a **new repo** (not `sentiment`).

---

## 0. Hard constraints (from the organizers' Participant Guide)

| Rule | Consequence for us |
|---|---|
| Starter repo = exactly one of `pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp` | Pick `click` (see §2) |
| **Forbidden: arbitrary repos/projects built in Django, Flask, FastAPI, React, Java, Kotlin** | Pipeline is a plain Python CLI. No web framework, no React UI anywhere (report = static HTML). The `sentiment` capstone is React/Express, so it must NOT host this work |
| Feature-development / behaviour-change tasks only. **No bug fixes.** | Classifier gate rejects anything that is a fix |
| Task starts from a real, unmodified commit (release tag ideal) where build + all existing tests pass | `prepare` stage verifies this and records the 40-char hash |
| Feature must not exist upstream | Novelty gate against upstream later tags / `main` / changelog |
| 5 substantially different tasks from one repo; rewording ≠ variation | Diversity gate (axes + behavioural distance) |
| Tests: no external network, no real credentials; no vulnerability/malware tasks | Verifier runs with `no-network`; rules gate |
| Harbor **0.25.x**, Docker running | `pip install "harbor==0.25.*"` |
| Package = `instruction.md` (only file the AI sees), `solution/`, `tests/` (+ `fail_to_pass.json`, `pass_to_pass.json`), `environment/Dockerfile`, `task.toml` (`base_commit`, license) | Generated + linted automatically |
| `nop` run → reward **0.0**; `oracle` run → reward **1.0** | Hard gate for every task |
| Reward: any regression fails → 0.0; all feature tests pass → 1.0; else share of passing feature tests | `tests/test.sh` computes this from the two JSON lists |
| Declare every model/tool used | Auto-generated "declared tools" table in the tech doc |

Deliverables: runnable source + setup docs · sample task packages tagged to the starting commit · validation evidence (logs, metrics, failure cases, mutation testing) · technical explanation · end-to-end walkthrough video.
Judging: **implementation & repeatability** (automation beats manual fixes) · **validity & evidence** · **task quality & novelty**.

> Open items I could not read from the cloud session: the organizers' **downloadable template** on the submission page, and the **Google Doc "detailed report"**. Both may fix details (exact `fail_to_pass.json` schema, `task.toml` fields). Get them first (§8).

---

## 1. What I verified in the cloud session (facts, not assumptions)

- `harbor==0.25.0` installs; CLI has `run`, `lint`, `check` (quality rubric), `init`, `view`, `task`.
- Harbor task layout: `instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh` (what the `oracle` agent runs), `tests/test.sh` (writes reward to `/logs/verifier/reward.txt`). `task.toml` supports `[verifier]`, `[agent]`, `[environment]` timeouts and a network policy (`no-network` / `public` / `allowlist`).
- A Docker daemon can run in the cloud container; image pulls were **not** tested.
- NOT verified: the organizers' fail_to_pass/pass_to_pass schema; any real `nop`/`oracle` run.

---

## 2. Repo choice: `pallets/click`

Python + pytest → seconds-long test runs, small Docker image, reliable judge reruns, rich surface for realistic features. Fallback: `zod` (bigger surface, slower/more fragile pnpm build). Avoid `jsoncpp` (C++/CMake build time).
Starting commit: latest stable **release tag** (check `git ls-remote --tags`), confirm full suite green in Docker on amd64.

---

## 3. Architecture — `tfactory`, a Python CLI

```
prepare → mine → select → synthesize → validate (repair loop) → package → report
```

1. **prepare** — clone repo at the tag; record 40-char hash; build the baseline image; run the full suite ×3 in Docker; keep only consistently-passing tests as `pass_to_pass` candidates; snapshot upstream later history for the novelty gate.
2. **mine** — build a repo map (public API, modules, tests, docs, changelog); LLM proposes ~15 candidate features, each with: axis tags, affected modules, an **exact interface contract** (names, signatures, messages), expected behaviours.
3. **select** — pick 5 maximising diversity across axes (new type / option relationship / group behaviour / output formatting / config sourcing / help rendering …) and difficulty spread; reject near-duplicates; reject anything that exists upstream or is a bug fix.
4. **synthesize** (per task, inside the baseline container) — separate agent contexts:
   - *Solver* writes the reference implementation → `solution/patch.diff` + `solve.sh` (`git apply`).
   - *Test writer* writes feature tests from the contract (not from the solution), then reconciles with the solution.
   - *Instruction writer* writes `instruction.md` from behaviour + contract only; no test names, no solution code.
5. **validate** — automated gates below; failures feed a bounded repair loop (max K rounds), never hand edits.
6. **package** — Harbor-conformant dirs, `task.toml` with `base_commit`/license, git tag per task.
7. **report** — evidence bundle + static HTML summary (no React).

### Validation gates (every task must pass all)

| Gate | Check |
|---|---|
| G1 structure | `harbor lint`, schema, 40-char `base_commit`, required files |
| G2 matrix | `harbor run -a nop` → 0.0 · `-a oracle` → 1.0 (the judges' exact commands) |
| G3 per-test | every `fail_to_pass` test fails on base and passes with solution; every `pass_to_pass` passes on both |
| G4 stability | nop and oracle repeated ×3, identical per-test outcomes (no flakiness) |
| G5 mutation | mutate the solution (operator mutants on changed lines + LLM "plausible wrong implementations"); feature tests must kill ≥ target % (start 80%); surviving mutants trigger test strengthening |
| G6 fairness | blind solver sees only `instruction.md`; if it fails, triage under-specification vs genuine difficulty; record solve rate as a difficulty signal; leakage check (no test names/solution in instruction) |
| G7 rules | no network use, not a bug fix, not upstream, no security-exploit content |
| G8 quality | `harbor check` rubric score recorded |

### Repeatability (the top judging criterion)

- Pin everything: Harbor, Python deps, base image digests, repo hash.
- **LLM record/replay**: every model call is cached; judges can re-run the whole pipeline offline in *replay* mode and get identical packages, or in *live* mode with their own key.
- One command: `make all` (and a `Dockerfile` for the pipeline runner that uses the host Docker socket).
- Fresh-clone dry run in a clean environment before submitting.

### Illustrative click feature seeds (pipeline must verify non-existence upstream)

`Duration`/`ByteSize` param types · mutually-exclusive / requires relationships between options · command aliases on groups · table output helper · config-file-backed defaults · richer help rendering. Spread across axes, not five of one kind.

---

## 4. Repo layout (new repo, e.g. `innodata-task-factory`)

```
CLAUDE.md                  # copy of task-factory/CLAUDE.md (rules live here)
README.md  Makefile  Dockerfile  pyproject.toml
tfactory/{cli.py,config.py,stages/*.py,gates/*.py,llm/{client,cache}.py,sandbox/docker.py,templates/}
prompts/                   # versioned prompts per agent role
tasks/click-<hash7>/task-01 … task-05/
evidence/<task>/{nop.log,oracle.log,flake.json,mutation.json,blind_solver.json,lint.txt}
docs/{TECHNICAL.md,RUNBOOK.md,DEMO_SCRIPT.md}
```
CLI built with `argparse` (or `typer`); validation models with `pydantic`. Nothing from the forbidden stack.

---

## 5. Schedule (IST, 4 days)

| When | Goal | Exit criterion |
|---|---|---|
| **Day 1 (Wed 2–Thu 3 Dec)** | Laptop setup; get template + Google Doc; **hand-build ONE golden task** to learn the Harbor/organizer format; `prepare` stage | `nop`=0.0 and `oracle`=1.0 on the golden task |
| **Day 2 (Thu 3–Fri 4)** | `mine` + `select` + `synthesize`; first fully automated task through G1–G3 | 1 task generated with no manual edits |
| **Day 3 (Fri 4–Sat 5)** | G4–G8, repair loop, LLM cache; generate all 5 | 5 tasks pass all gates |
| **Day 4 (Sat 5–Sun 6)** | Fresh-clone dry run, replay mode, evidence, TECHNICAL.md, demo video, submit | Submitted by Sat night; Sun is buffer |

Cut-line if time runs short: G5 mutation (strongly recommended, keep) > G6 blind solver > G8 rubric.

---

## 6. Laptop setup checklist

1. Docker Desktop (or Engine) **running**; on Windows use WSL2. On Apple Silicon build with `--platform linux/amd64` so results match the judges' standard environment.
2. Python 3.11+, git, Node not required for click.
3. `pip install "harbor==0.25.*"` · `harbor --version` shows 0.25.x.
4. Model API key exported as an environment variable (never committed). Decide budget + models; **declare them** in the tech doc.
5. New repo from this plan; copy `CLAUDE.md` to its root; open Claude Code there.

---

## 7. Risks

| Risk | Mitigation |
|---|---|
| Organizer template differs from Harbor's default | Golden task + `harbor lint` first; adapt templates before scaling |
| Tests over-specify names the instruction never mentions | Contract in `instruction.md`; G6 blind solver + leakage check |
| Flaky tests / slow builds sink repeatability | G4 ×3; cache images; keep click |
| Judges lack our API key | Record/replay mode |
| Generated feature already upstream | Novelty gate vs later tags / `main` |
| Time | Golden task on day 1; automation before polish |

---

## 8. Needed from you

1. Download the **template** from the submission page and the **Google Doc** (export PDF) → put them in the new repo's `docs/inputs/`.
2. Model/API access + budget; which models you are willing to declare.
3. Confirm repo = `click` and the new repo name/location.
4. Team size and who records the demo video.
