"""Run the whole factory: mine -> select (gate) -> (synthesize -> package -> validate -> mutate) per task."""

from __future__ import annotations

import json
import os
import shutil
import time
import traceback
from pathlib import Path

from .. import config, llm, progress, sandbox
from ..repo import RepoView, project_facts
from . import mine, mutate, package, select, synthesize, validate

# Evidence folders that belong to the run as a whole, not to one candidate.
RUN_LEVEL_EVIDENCE = {"stages", "prepare", "replay-check", "container-check", "agent-runs"}


def _state(run_dir: Path) -> dict:
    return json.loads((run_dir / "state.json").read_text(encoding="utf-8"))


def _ledger_lines() -> list[dict]:
    if not llm.LEDGER.exists():
        return []
    return [json.loads(line) for line in llm.LEDGER.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_one(cand: dict, state: dict, repo: Path, run_dir: Path, tasks_root: Path,
              instruction_style: str = "spec") -> dict:
    """Candidate -> validated task folder. Raises on any failure; nothing is patched by hand.

    `instruction_style="issue"` is the opt-in description style (see synthesize.py); the default is unchanged."""
    baseline = set(json.loads((run_dir / "baseline_passing.json").read_text(encoding="utf-8")))
    evidence = config.ROOT / "evidence" / cand["id"]
    task_dir = tasks_root / f"{state['repo_name']}-{state['commit'][:7]}" / cand["id"]
    spent0 = llm.spent_usd()
    t0 = time.time()
    for stale in (evidence, config.ROOT / "out" / cand["id"]):  # a rebuild starts from clean evidence
        shutil.rmtree(stale, ignore_errors=True)

    if instruction_style == "spec":
        spec = synthesize.synthesize(cand, state, repo, evidence, baseline)
    else:
        spec = synthesize.synthesize(cand, state, repo, evidence, baseline, instruction_style=instruction_style)
    specs_dir = config.ROOT / "specs" / "generated"
    specs_dir.mkdir(parents=True, exist_ok=True)
    (specs_dir / f"{cand['id']}.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")

    with progress.stage("package", "Harbor task folder + test lists from 3 base and 3 reference runs"):
        lists = package.package(spec, state, task_dir, evidence)
    with progress.stage("validate", "harbor lint, then the judges' nop and oracle runs"):
        report = validate.validate(task_dir, config.ROOT / "out" / cand["id"], evidence)
    progress.log(f"  nop reward {report['nop']['reward']} (want 0.0), oracle reward {report['oracle']['reward']} (want 1.0), "
                 f"lint {'clean' if report['lint']['ok'] else 'issues'}")
    if not report["passed"]:
        raise RuntimeError(f"validation matrix failed: nop={report['nop']['reward']} oracle={report['oracle']['reward']} lint_ok={report['lint']['ok']}")

    with progress.stage("offline check", "feature tests with Docker networking disabled"):
        offline = validate.offline_check(spec, f"tfactory-{cand['id']}:verifier", evidence)
    if not offline["passed"]:
        raise RuntimeError(f"feature tests need the network or fail offline: {offline['failed'][:5]}")
    with progress.stage("mutation testing", f"up to {mutate.MAX_MUTANTS} mutants of the reference solution"):
        mutation = mutate.run(spec, state, evidence)
        view = RepoView(repo, state["commit"])
        mutation["survivor_triage"] = mutate.triage(mutation, (evidence / "contract.md").read_text(encoding="utf-8"),
                                                    spec["solution_patch"], project_facts(view, state)["PROJECT"], cand["id"])
        (evidence / "mutation.json").write_text(json.dumps(mutation, indent=1), encoding="utf-8")
    progress.log(f"  mutants killed {mutation['killed']}/{mutation['total']} ({mutation.get('eligible')} eligible); "
                 f"survivors by class: {mutation['survivor_triage'].get('counts')}")
    synthesis = json.loads((evidence / "synthesis.json").read_text(encoding="utf-8"))
    return {
        "id": cand["id"], "axis": cand["axis"], "change_kind": cand.get("change_kind"), "difficulty": cand.get("difficulty"),
        "extension_point": cand.get("extension_point"), "task_dir": Path(task_dir).as_posix(), "lists": lists,
        "nop": report["nop"]["reward"], "oracle": report["oracle"]["reward"],
        "mutation": {k: mutation.get(k) for k in ("total", "killed", "score", "eligible", "capped")},
        "mutation_survivor_classes": mutation["survivor_triage"].get("counts"),
        "patch": synthesis.get("patch"), "instruction_chars": synthesis.get("instruction_chars"),
        "solver_rounds": len(synthesis.get("rounds", [])),
        "llm_cost_usd": round(llm.spent_usd() - spent0, 4), "seconds": round(time.time() - t0),
        **({"instruction_style": instruction_style} if instruction_style != "spec" else {}),
    }


def run(repo: Path, run_dir: Path, tasks_root: Path, count: int = 5, mine_count: int = 16,
        exclude: tuple[str, ...] | list[str] = (), issue_style: tuple[str, ...] | list[str] = ()) -> dict:
    """`exclude`: candidate ids the operator rules out before the gate (`tfactory run --exclude ID`). Empty by default,
    and then the run is exactly the same as without the option. Every exclusion is recorded in the selection evidence
    and in the run summary (`options`).

    `issue_style`: candidate ids whose description is written in the opt-in issue style (`--issue-style ID`), if they
    are built. Empty by default; recorded in the run summary (`options`) and in the selection decision."""
    exclude = tuple(exclude)
    issue_style = tuple(issue_style)
    state = _state(run_dir)
    view = RepoView(repo, state["commit"])
    facts = project_facts(view, state)
    ledger_start = len(_ledger_lines())
    started = time.time()
    stage_dir = config.ROOT / "evidence" / "stages"
    stage_dir.mkdir(parents=True, exist_ok=True)

    with progress.stage("mine", f"propose {mine_count} candidate features, drop names that exist upstream"):
        mined = mine.mine(state, repo, run_dir, mine_count)
        if len(mined["accepted"]) < count * 2:
            mined = mine.mine(state, repo, run_dir, mine_count, attempt=1)
    progress.log(f"  {len(mined['accepted'])} candidates accepted, {len(mined['dropped_not_novel'])} dropped as not novel, "
                 f"{len(mined['malformed'])} malformed")
    with progress.stage("select", "rank candidates on quality"):
        queue = select.ordered_queue(mined["accepted"], run_dir, facts)

    for stale in run_dir.glob("failure-*.txt"):  # tracebacks from earlier runs would be misleading
        stale.unlink()
    # Evidence of candidates that are not part of this run (or of earlier attempts at these candidates) would be mistaken
    # for this run's; earlier evidence stays in git history.
    for child in (config.ROOT / "evidence").iterdir():
        is_candidate = (child / "contract.md").exists() or (child / "failure.txt").exists()
        if child.is_dir() and child.name not in RUN_LEVEL_EVIDENCE and is_candidate:
            shutil.rmtree(child, ignore_errors=True)

    accepted: list[dict] = []
    built: list[dict] = []
    log: list[dict] = []
    decisions: list[dict] = []
    finished: set[str] = set()  # built, failed, or rejected for a reason that cannot change later in the run
    novelty: dict[str, dict] = {}

    def save_stage_evidence() -> None:
        (stage_dir / "mining.json").write_text(json.dumps(mined, indent=1), encoding="utf-8")
        (stage_dir / "ranked-queue.json").write_text(json.dumps([c["id"] for c in queue], indent=1), encoding="utf-8")
        (stage_dir / "selection.json").write_text(json.dumps(decisions, indent=1), encoding="utf-8")

    def attempt(pass_name: str, max_per_difficulty: int) -> None:
        for cand in queue:
            if len(built) >= count:
                return
            if cand["id"] in finished:
                continue
            decision = {"id": cand["id"], "pass": pass_name, "chosen_so_far": [c["id"] for c in accepted]}
            decisions.append(decision)
            if cand["id"] in exclude:
                decision["decision"] = "skipped (excluded by the operator: --exclude)"
                finished.add(cand["id"])
                log.append({"id": cand["id"], "status": "skipped", "reason": "excluded by the operator (--exclude)"})
                continue
            conflicts = select.structural_conflicts(accepted, cand, facts, max_per_difficulty)
            decision["structural_conflicts"] = conflicts
            if conflicts:
                decision["decision"] = "skipped (structural gate)"
                continue
            if cand["id"] not in novelty:
                with progress.stage("gate: behaviour-level novelty", cand["id"]):
                    novelty[cand["id"]] = select.novelty_check(cand, view, facts)
            decision["novelty"] = novelty[cand["id"]]
            if novelty[cand["id"]]["exists_already"]:
                decision["decision"] = "skipped (the library already has this behaviour)"
                finished.add(cand["id"])
                log.append({"id": cand["id"], "status": "skipped", "reason": "behaviour already exists: "
                            + str(novelty[cand["id"]].get("evidence", ""))[:300]})
                continue
            with progress.stage("gate: mechanic check", f"{cand['id']} vs {len(accepted)} chosen"):
                mechanic = select.mechanic_check(accepted, cand, facts)
            decision["mechanic"] = mechanic
            if mechanic["conflict"]:
                decision["decision"] = "skipped (same core mechanic or user-visible behaviour as a chosen task)"
                finished.add(cand["id"])  # the chosen set only grows, so the conflict stays
                log.append({"id": cand["id"], "status": "skipped", "reason": "same mechanic as a chosen task: " + "; ".join(
                    str(r.get("reason")) for r in mechanic.get("comparisons", []) if r.get("same_core_mechanic") or r.get("same_user_visible_behaviour"))[:400]})
                continue
            decision["decision"] = "build"
            finished.add(cand["id"])
            save_stage_evidence()
            progress.log(f"[{len(built) + 1}/{count}] building {cand['id']} ({cand['axis']}, {cand.get('change_kind')}, "
                         f"{cand.get('difficulty')})")
            try:
                if cand["id"] in issue_style:
                    decision["instruction_style"] = "issue (operator option --issue-style)"
                    result = build_one(cand, state, repo, run_dir, tasks_root, instruction_style="issue")
                else:
                    result = build_one(cand, state, repo, run_dir, tasks_root)
            except (llm.ReplayMiss, llm.BudgetExceeded, synthesize.PackagingMismatch):
                save_stage_evidence()
                raise  # not a property of the candidate (or a pipeline defect): stop the run instead of moving on
            except Exception as exc:  # a failed candidate is replaced automatically, never hand-fixed
                if sandbox.is_infrastructure_failure(exc):
                    # Docker, Harbor or the host failed, not the candidate: stop, so the result never depends on the machine.
                    decision["outcome"] = "stopped (infrastructure failure)"
                    save_stage_evidence()
                    (run_dir / f"failure-{cand['id']}.txt").write_text(traceback.format_exc(), encoding="utf-8")
                    progress.log(f"    infrastructure failure, run stopped: {type(exc).__name__}: {str(exc)[:200]}")
                    if isinstance(exc, sandbox.InfrastructureError):
                        raise
                    raise sandbox.InfrastructureError(
                        f"building {cand['id']} failed because of the environment, not the candidate "
                        f"({type(exc).__name__}: {str(exc)[:300]}); the run is stopped. Fix the environment and run again.") from exc
                log.append({"id": cand["id"], "status": "failed", "reason": f"{type(exc).__name__}: {str(exc)[:600]}"})
                decision["outcome"] = "failed"
                trace = traceback.format_exc()
                (run_dir / f"failure-{cand['id']}.txt").write_text(trace, encoding="utf-8")
                failed_dir = config.ROOT / "evidence" / cand["id"]  # the failure case is part of the validation evidence
                failed_dir.mkdir(parents=True, exist_ok=True)
                (failed_dir / "failure.txt").write_text(trace, encoding="utf-8")
                progress.log(f"    failed: {str(exc)[:200]}")
                continue
            decision["outcome"] = "built"
            accepted.append(cand)
            built.append(result)
            log.append({"id": cand["id"], "status": "built", **{k: result[k] for k in ("llm_cost_usd", "seconds")},
                        "mutation_score": result["mutation"]["score"]})
            progress.log(f"    built: f2p={result['lists']['fail_to_pass']} p2p={result['lists']['pass_to_pass']} "
                         f"mutants killed {result['mutation']['killed']}/{result['mutation']['total']} cost=${result['llm_cost_usd']}")

    attempt("strict", select.MAX_PER_DIFFICULTY)
    if len(built) < count:  # queue exhausted: ask for more candidates once, then keep the same strict gate
        with progress.stage("mine", "more candidates (the queue ran out)"):
            mined = mine.mine(state, repo, run_dir, mine_count, attempt=1)
            queue = select.ordered_queue(mined["accepted"], run_dir, facts)
        attempt("strict, after mining more", select.MAX_PER_DIFFICULTY)
    if len(built) < count:  # last resort, recorded as such: allow one more task of the same difficulty
        attempt("relaxed difficulty spread", select.MAX_PER_DIFFICULTY + 1)
    save_stage_evidence()

    root = tasks_root / f"{state['repo_name']}-{state['commit'][:7]}"
    keep = {b["id"] for b in built}
    if root.exists() and len(built) >= count:
        for child in root.iterdir():  # generated folders from earlier runs that are not part of this result
            if child.is_dir() and child.name not in keep:
                shutil.rmtree(child)
        specs_dir = config.ROOT / "specs" / "generated"
        for spec_file in specs_dir.glob("*.json") if specs_dir.exists() else []:
            if spec_file.stem not in keep:
                spec_file.unlink()

    calls = _ledger_lines()[ledger_start:]
    summary = {
        "commit": state["commit"], "requested": count, "options": {"count": count, "exclude": list(exclude),
                                                                   **({"issue_style": list(issue_style)} if issue_style else {})},
        "built": built, "log": log,
        "diversity": select.diversity_report(accepted, decisions, facts),
        "llm_this_run": {
            "mode": os.environ.get("TFACTORY_LLM_MODE", "auto"),
            "live_calls": llm.STATS["live"], "exact_cache_hits": llm.STATS["cache"],
            "replay_fallbacks": llm.STATS["fallback"], "fallback_steps": llm.STATS["fallback_steps"],
            "ledger_lines": len(calls), "cost_usd": round(sum(c.get("cost_usd", 0) for c in calls), 4),
            "input_tokens": sum(c.get("input_tokens", 0) for c in calls),
            "output_tokens": sum(c.get("output_tokens", 0) for c in calls),
            "first_call": calls[0]["ts"] if calls else None, "last_call": calls[-1]["ts"] if calls else None,
        },
        "llm_spent_usd_all_time": llm.spent_usd(),
        "seconds": round(time.time() - started),
    }
    (config.ROOT / "evidence").mkdir(exist_ok=True)
    (config.ROOT / "evidence" / "run-summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (config.ROOT / "evidence" / "stages" / "llm-requests.json").write_text(json.dumps(llm.CALLS, indent=1), encoding="utf-8")
    progress.log(f"run finished: {len(built)}/{count} tasks built; model calls: {llm.STATS['live']} live, "
                 f"{llm.STATS['cache']} exact cache hits, {llm.STATS['fallback']} replay fallbacks; "
                 f"${summary['llm_this_run']['cost_usd']} spent in this run")
    return summary
