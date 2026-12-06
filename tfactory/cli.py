"""tfactory command line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import config, llm


def _run_dir(args) -> Path:
    return Path(args.run_dir) if args.run_dir else config.ROOT / "runs" / "current"


def _docker_preflight() -> None:
    """Every command that starts containers checks first that the Docker daemon answers (clear message, exit code 3)."""
    from . import sandbox

    sandbox.check_docker()


def cmd_prepare(args) -> int:
    _docker_preflight()
    from .stages import prepare

    state = prepare.prepare(Path(args.repo), args.commit, _run_dir(args))
    print(json.dumps({k: v for k, v in state.items() if k != "baseline"}, indent=2))
    print("baseline:", json.dumps({k: v for k, v in state["baseline"].items() if k != "unstable_ids"}))
    return 0


def cmd_package(args) -> int:
    from .stages import package

    run = _run_dir(args)
    state = json.loads((run / "state.json").read_text(encoding="utf-8"))
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    task_dir = Path(args.out) / f"{state['repo_name']}-{state['commit'][:7]}" / spec["id"]
    summary = package.package(spec, state, task_dir, config.ROOT / "evidence" / spec["id"])
    print(json.dumps(summary), "->", task_dir)
    return 0


def cmd_validate(args) -> int:
    _docker_preflight()
    from .stages import validate

    task_dir = Path(args.task)
    report = validate.validate(task_dir, config.ROOT / "out" / task_dir.name, config.ROOT / "evidence" / task_dir.name)
    print(json.dumps({k: report[k] for k in ("task", "passed")} | {"nop": report["nop"]["reward"], "oracle": report["oracle"]["reward"], "lint_ok": report["lint"]["ok"]}))
    return 0 if report["passed"] else 1


def cmd_mine(args) -> int:
    from .stages import mine

    run = _run_dir(args)
    state = json.loads((run / "state.json").read_text(encoding="utf-8"))
    out = mine.mine(state, Path(args.repo), run, count=args.count)
    print(json.dumps({"proposed": out["proposed"], "accepted": [(c["id"], c["axis"]) for c in out["accepted"]],
                      "dropped_not_novel": [d["id"] for d in out["dropped_not_novel"]],
                      "malformed": out["malformed"], "spent_usd": llm.spent_usd()}, indent=1))
    return 0


def cmd_build(args) -> int:
    _docker_preflight()
    from .stages import orchestrate

    run = _run_dir(args)
    state = json.loads((run / "state.json").read_text(encoding="utf-8"))
    cands = json.loads((run / "candidates.json").read_text(encoding="utf-8"))["accepted"]
    cand = next(c for c in cands if c["id"] == args.id)
    result = orchestrate.build_one(cand, state, Path(args.repo), run, Path(args.out),
                                   instruction_style="issue" if args.issue_style else "spec")
    print(json.dumps(result, indent=1))
    _print_llm_sources()
    return 0


def _print_llm_sources() -> None:
    s = llm.STATS
    print(f"model calls: {s['live']} live, {s['cache']} exact cache hits, {s['fallback']} replay fallbacks", file=sys.stderr)


def cmd_run(args) -> int:
    _docker_preflight()
    from .stages import orchestrate

    summary = orchestrate.run(Path(args.repo), _run_dir(args), Path(args.out), count=args.count,
                              exclude=args.exclude or (), issue_style=args.issue_style or ())
    print(json.dumps({"built": [b["id"] for b in summary["built"]], "llm_this_run": summary["llm_this_run"]}, indent=1))
    return 0 if len(summary["built"]) >= args.count else 1


def cmd_agent_run(args) -> int:
    _docker_preflight()
    from .stages import agentrun

    summary = agentrun.run(Path(args.task), args.agent, args.model, args.max_budget_usd, attempts=args.attempts,
                           label=args.label, agent_setup_timeout_multiplier=args.agent_setup_timeout_multiplier)
    print(json.dumps({k: summary[k] for k in ("task", "agent", "model", "seconds")}
                     | {"rewards": [t["reward"] for t in summary["trials"]], "usage": [t["usage"] for t in summary["trials"]]}))
    return 0


def cmd_offline_check(args) -> int:
    _docker_preflight()
    from .stages import validate

    spec = json.loads((config.ROOT / "specs" / "generated" / f"{args.id}.json").read_text(encoding="utf-8"))
    result = validate.offline_check(spec, f"tfactory-{args.id}:verifier", config.ROOT / "evidence" / args.id)
    print(json.dumps({"id": args.id, **{k: result[k] for k in ("tests", "passed")}, "failed": result["failed"][:5]}))
    return 0 if result["passed"] else 1


def cmd_report(args) -> int:
    from .stages import report

    print(report.build(Path(args.out), config.ROOT / "report"))
    return 0


def cmd_llm_check(args) -> int:
    """Tiny call to confirm the key and model work; prints spend so far (never the key)."""
    from . import llm

    result = llm.complete("llm-check", "Reply with exactly the word OK.", "ping", max_tokens=200, effort="low")
    print(json.dumps({"model": llm.MODEL, "reply": result.text.strip()[:40], "cached": result.cached,
                      "call_cost_usd": round(result.cost_usd, 6), "spent_usd": llm.spent_usd(),
                      "budget_usd": llm.budget_usd()}))
    return 0


def main(argv: list[str] | None = None) -> int:
    config.load_dotenv()
    parser = argparse.ArgumentParser(prog="tfactory", description="Automated Harbor task factory")
    parser.add_argument("--run-dir", help="working directory for a run (default: runs/current)")
    parser.add_argument("--replay-fallback", action="store_true",
                        help="in replay mode, answer a request that was not recorded exactly with the response recorded for the "
                             "same step label (lenient; every use is counted and reported). Default: strict exact replay")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("prepare", help="verify the starting commit and baseline the test suite")
    p.add_argument("--repo", required=True, help="local clone of the starter repository")
    p.add_argument("--commit", required=True, help="starting commit or release tag")
    p.set_defaults(fn=cmd_prepare)

    p = sub.add_parser("package", help="render a task spec into a Harbor task folder")
    p.add_argument("--spec", required=True, help="task spec JSON")
    p.add_argument("--out", default="tasks", help="output root (default: tasks)")
    p.set_defaults(fn=cmd_package)

    p = sub.add_parser("validate", help="harbor lint + nop (0.0) + oracle (1.0)")
    p.add_argument("--task", required=True, help="task directory")
    p.set_defaults(fn=cmd_validate)

    p = sub.add_parser("mine", help="propose candidate features and drop those that exist upstream")
    p.add_argument("--repo", required=True, help="local clone of the starter repository")
    p.add_argument("--count", type=int, default=16, help="how many candidates to ask for")
    p.set_defaults(fn=cmd_mine)

    p = sub.add_parser("build", help="build and validate one mined candidate by id")
    p.add_argument("--repo", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--out", default="tasks")
    p.add_argument("--issue-style", action="store_true",
                   help="opt-in: write the description like an issue a user would open (shorter; see docs/TECHNICAL.md)")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("run", help="mine -> select -> build + validate until --count tasks pass")
    p.add_argument("--repo", required=True)
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--out", default="tasks")
    p.add_argument("--exclude", action="append", metavar="ID",
                   help="rule out a candidate id before the gate (repeatable; recorded in the run summary and the "
                        "selection evidence)")
    p.add_argument("--issue-style", action="append", metavar="ID",
                   help="opt-in, repeatable: if this candidate is built, write its description like an issue a user "
                        "would open (shorter, fewer enumerated rules); recorded in the run summary")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("offline-check", help="run a task's feature tests with Docker networking disabled")
    p.add_argument("--id", required=True)
    p.set_defaults(fn=cmd_offline_check)

    p = sub.add_parser("report", help="write the static HTML evidence report to report/index.html")
    p.add_argument("--out", default="tasks")
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("agent-run", help="solver evidence: run a real agent on a task through harbor (needs a key)")
    p.add_argument("--task", required=True, help="task directory")
    p.add_argument("--agent", default="claude-code")
    p.add_argument("--model", default="anthropic/claude-sonnet-5-5")
    p.add_argument("--attempts", type=int, default=1)
    p.add_argument("--max-budget-usd", type=float, default=3.0, help="spend cap per attempt, enforced by the agent")
    p.add_argument("--label", default=None, help="evidence folder name (default <agent>-<model>)")
    p.add_argument("--agent-setup-timeout-multiplier", type=float, default=None,
                   help="passed to harbor run: more time for installing the agent in the container (harness only)")
    p.set_defaults(fn=cmd_agent_run)

    p = sub.add_parser("llm-check", help="confirm the API key and model work (costs a fraction of a cent)")
    p.set_defaults(fn=cmd_llm_check)

    args = parser.parse_args(argv)
    if args.replay_fallback:
        os.environ["TFACTORY_REPLAY_FALLBACK"] = "1"
    from .sandbox import InfrastructureError

    try:
        return args.fn(args)
    except InfrastructureError as exc:
        print(f"tfactory: environment problem, nothing was discarded: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
