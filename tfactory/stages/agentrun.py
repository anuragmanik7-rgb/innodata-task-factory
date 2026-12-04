"""Solver evidence: run a real coding agent on a finished task through Harbor and keep what it did.

This is not part of task generation and not a gate. It answers one question for the judges: can a capable agent that
sees only instruction.md solve the task, and if not, what did it get wrong? The command is the judges' own `harbor run`
with a real agent instead of nop/oracle:

    harbor run -p <task> -a <agent> -m <model> -k <attempts> -o <out> -y --ak max_budget_usd=<cap>

The API key is passed to Harbor only through the environment (ANTHROPIC_API_KEY); it is never written anywhere.
Results go to evidence/agent-runs/<task>/<agent>-<n>/: reward, Harbor result.json, the agent's patch, verifier logs and
a summary with cost and token counts read from Harbor's result.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .. import config, llm, progress
from .validate import harbor_bin


def _find(root: Path, name: str) -> list[Path]:
    return sorted(root.glob(f"**/{name}"), key=lambda p: p.stat().st_mtime)


def _numbers(obj, keys: tuple[str, ...]) -> dict:
    """Collect numeric fields with the given names anywhere in a JSON document (Harbor nests agent usage)."""
    found: dict[str, float] = {}

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in keys and isinstance(v, (int, float)) and not isinstance(v, bool):
                    found[k] = found.get(k, 0) + v
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(obj)
    return found


def run(task_dir: Path, agent: str, model: str, max_budget_usd: float, attempts: int = 1, label: str | None = None,
        agent_setup_timeout_multiplier: float | None = None) -> dict:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set (environment variable or gitignored .env)")
    task_dir = Path(task_dir)
    # Worst case: every attempt spends its whole per-attempt budget. Refused if that would pass the overall cap.
    llm.check_budget(f"agent run on {task_dir.name}", max_budget_usd * attempts)
    name = label or f"{agent}-{model.split('/')[-1]}"
    out_dir = config.ROOT / "out" / "agent-runs" / task_dir.name / name
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    cmd = [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-m", model, "-k", str(attempts), "-o", str(out_dir),
           "-y", "--ak", f"max_budget_usd={max_budget_usd}"]
    if agent_setup_timeout_multiplier:
        # Harness setting only (time allowed for installing the agent in the container); the task is unchanged.
        cmd += ["--agent-setup-timeout-multiplier", str(agent_setup_timeout_multiplier)]
    started = time.time()
    with progress.stage("agent run", f"{agent} ({model}) on {task_dir.name}, budget cap ${max_budget_usd} per attempt"):
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    elapsed = round(time.time() - started)

    evidence = config.ROOT / "evidence" / "agent-runs" / task_dir.name / name
    shutil.rmtree(evidence, ignore_errors=True)
    evidence.mkdir(parents=True)
    (evidence / "harbor-output.txt").write_text((proc.stdout or "") + "\n" + (proc.stderr or ""), encoding="utf-8")

    trials = []
    for result_file in _find(out_dir, "result.json"):
        trial = result_file.parent
        if not (trial / "verifier").exists() and not (trial / "agent").exists():
            continue  # the job-level result
        dest = evidence / f"attempt-{len(trials) + 1}"
        dest.mkdir()
        shutil.copy(result_file, dest / "result.json")
        for rel in ("verifier/reward.txt", "verifier/test-stdout.txt", "verifier/pytest.log", "verifier/outcomes.json"):
            if (trial / rel).exists():
                shutil.copy(trial / rel, dest / Path(rel).name)
        for patch in _find(trial, "agent.patch"):
            shutil.copy(patch, dest / "agent.patch")
        reward_file = trial / "verifier" / "reward.txt"
        reward = None
        if reward_file.exists():
            try:
                reward = float(reward_file.read_text().strip())
            except ValueError:
                reward = None
        data = json.loads(result_file.read_text(encoding="utf-8"))
        usage = _numbers(data, ("cost_usd", "n_input_tokens", "n_output_tokens", "n_cache_tokens", "total_cost_usd"))
        outcomes = {}
        if (dest / "outcomes.json").exists():
            outcomes = json.loads((dest / "outcomes.json").read_text(encoding="utf-8"))
        f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        failed_f2p = sorted(t for t in f2p if outcomes and outcomes.get(t) != "passed")
        trials.append({"attempt": len(trials) + 1, "reward": reward, "usage": usage,
                       "fail_to_pass_total": len(f2p), "fail_to_pass_failed": failed_f2p if outcomes else "unknown",
                       "patch_lines": (dest / "agent.patch").read_text(encoding="utf-8", errors="replace").count("\n")
                       if (dest / "agent.patch").exists() else None})
    summary = {"task": task_dir.name, "agent": agent, "model": model, "attempts": attempts, "max_budget_usd_per_attempt": max_budget_usd,
               "agent_setup_timeout_multiplier": agent_setup_timeout_multiplier, "harbor_exit_code": proc.returncode, "seconds": elapsed, "trials": trials,
               "command": " ".join(c if not c.endswith(("harbor", "harbor.exe")) else "harbor" for c in cmd).replace(
                   str(config.ROOT) + os.sep, "")}
    (evidence / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    spent = sum((t["usage"].get("cost_usd") or t["usage"].get("total_cost_usd") or 0) for t in trials)
    llm.record_solver_spend(f"agent run {agent} ({model}) on {task_dir.name} [{name}]", spent)
    return summary
