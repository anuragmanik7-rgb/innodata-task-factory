"""Run the whole factory: mine -> select -> (synthesize -> package -> validate -> mutate) per task."""

from __future__ import annotations

import json
import shutil
import time
import traceback
from pathlib import Path

from .. import config, llm
from . import mine, mutate, package, select, synthesize, validate


def _state(run_dir: Path) -> dict:
    return json.loads((run_dir / "state.json").read_text(encoding="utf-8"))


def build_one(cand: dict, state: dict, repo: Path, run_dir: Path, tasks_root: Path) -> dict:
    """Candidate -> validated task folder. Raises on any failure; nothing is patched by hand."""
    baseline = set(json.loads((run_dir / "baseline_passing.json").read_text(encoding="utf-8")))
    evidence = config.ROOT / "evidence" / cand["id"]
    task_dir = tasks_root / f"{state['repo_name']}-{state['commit'][:7]}" / cand["id"]
    spent0 = llm.spent_usd()
    t0 = time.time()
    for stale in (evidence, config.ROOT / "out" / cand["id"]):  # a rebuild starts from clean evidence
        shutil.rmtree(stale, ignore_errors=True)

    spec = synthesize.synthesize(cand, state, repo, evidence, baseline)
    specs_dir = config.ROOT / "specs" / "generated"
    specs_dir.mkdir(parents=True, exist_ok=True)
    (specs_dir / f"{cand['id']}.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")

    lists = package.package(spec, state, task_dir, evidence)
    report = validate.validate(task_dir, config.ROOT / "out" / cand["id"], evidence)
    if not report["passed"]:
        raise RuntimeError(f"validation matrix failed: nop={report['nop']['reward']} oracle={report['oracle']['reward']} lint_ok={report['lint']['ok']}")

    offline = validate.offline_check(spec, f"tfactory-{cand['id']}:verifier", evidence)
    if not offline["passed"]:
        raise RuntimeError(f"feature tests need the network or fail offline: {offline['failed'][:5]}")
    mutation = mutate.run(spec, state, evidence)
    return {
        "id": cand["id"], "axis": cand["axis"], "task_dir": str(task_dir), "lists": lists,
        "nop": report["nop"]["reward"], "oracle": report["oracle"]["reward"],
        "mutation_score": mutation["score"], "llm_cost_usd": round(llm.spent_usd() - spent0, 4),
        "seconds": round(time.time() - t0),
    }


def run(repo: Path, run_dir: Path, tasks_root: Path, count: int = 5, mine_count: int = 14) -> dict:
    state = _state(run_dir)
    cand_file = run_dir / "candidates.json"
    mined = json.loads(cand_file.read_text(encoding="utf-8")) if cand_file.exists() else mine.mine(state, repo, run_dir, mine_count)
    if len(mined["accepted"]) < count * 2:
        mined = mine.mine(state, repo, run_dir, mine_count, attempt=1)
    queue = select.ordered_queue(mined["accepted"], run_dir)

    # Keep the mining and selection outputs with the rest of the evidence (runs/ is not committed).
    stage_dir = config.ROOT / "evidence" / "stages"
    stage_dir.mkdir(parents=True, exist_ok=True)
    (stage_dir / "mining.json").write_text(json.dumps(mined, indent=1), encoding="utf-8")
    (stage_dir / "ranked-queue.json").write_text(json.dumps([c["id"] for c in queue], indent=1), encoding="utf-8")
    for stale in run_dir.glob("failure-*.txt"):  # tracebacks from earlier runs would be misleading
        stale.unlink()
    for cand in mined["accepted"]:  # evidence of earlier attempts at these candidates would be mistaken for this run's
        shutil.rmtree(config.ROOT / "evidence" / cand["id"], ignore_errors=True)

    accepted: list[dict] = []
    built: list[dict] = []
    log: list[dict] = []
    for cand in queue:
        if len(built) >= count:
            break
        if not select.compatible(accepted, cand):
            log.append({"id": cand["id"], "status": "skipped", "reason": "not different enough from the tasks already built (diversity gate)"})
            continue
        print(f"[{len(built) + 1}/{count}] {cand['id']} ({cand['axis']}) ...", flush=True)
        try:
            result = build_one(cand, state, repo, run_dir, tasks_root)
        except Exception as exc:  # a failed candidate is replaced automatically, never hand-fixed
            log.append({"id": cand["id"], "status": "failed", "reason": f"{type(exc).__name__}: {str(exc)[:600]}"})
            trace = traceback.format_exc()
            (run_dir / f"failure-{cand['id']}.txt").write_text(trace, encoding="utf-8")
            failed_dir = config.ROOT / "evidence" / cand["id"]  # the failure case is part of the validation evidence
            failed_dir.mkdir(parents=True, exist_ok=True)
            (failed_dir / "failure.txt").write_text(trace, encoding="utf-8")
            print(f"    failed: {str(exc)[:200]}", flush=True)
            continue
        accepted.append(cand)
        built.append(result)
        log.append({"id": cand["id"], "status": "built", **{k: result[k] for k in ("mutation_score", "llm_cost_usd", "seconds")}})
        print(f"    built: f2p={result['lists']['fail_to_pass']} p2p={result['lists']['pass_to_pass']} "
              f"mutation={result['mutation_score']} cost=${result['llm_cost_usd']}", flush=True)

    root = tasks_root / f"{state['repo_name']}-{state['commit'][:7]}"
    keep = {b["id"] for b in built}
    if root.exists() and len(built) >= count:
        for child in root.iterdir():  # generated folders from earlier runs that are not part of this result
            if child.is_dir() and child.name not in keep:
                shutil.rmtree(child)

    summary = {
        "commit": state["commit"], "requested": count, "built": built, "log": log,
        "diversity": select.diversity_report(accepted), "llm_spent_usd": llm.spent_usd(),
    }
    (config.ROOT / "evidence").mkdir(exist_ok=True)
    (config.ROOT / "evidence" / "run-summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary
