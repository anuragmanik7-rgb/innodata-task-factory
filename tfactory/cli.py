"""tfactory command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config


def _run_dir(args) -> Path:
    return Path(args.run_dir) if args.run_dir else config.ROOT / "runs" / "current"


def cmd_prepare(args) -> int:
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
    from .stages import validate

    task_dir = Path(args.task)
    report = validate.validate(task_dir, config.ROOT / "out" / task_dir.name, config.ROOT / "evidence" / task_dir.name)
    print(json.dumps({k: report[k] for k in ("task", "passed")} | {"nop": report["nop"]["reward"], "oracle": report["oracle"]["reward"], "lint_ok": report["lint"]["ok"]}))
    return 0 if report["passed"] else 1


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

    p = sub.add_parser("llm-check", help="confirm the API key and model work (costs a fraction of a cent)")
    p.set_defaults(fn=cmd_llm_check)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
