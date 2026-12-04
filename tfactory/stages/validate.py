"""Stage 6: run the organizers' validation matrix (harbor lint, nop = 0.0, oracle = 1.0)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .. import sandbox


def harbor_bin() -> str:
    exe = Path(sys.executable).with_name("harbor.exe" if os.name == "nt" else "harbor")
    found = str(exe) if exe.exists() else shutil.which("harbor")
    if not found:
        raise RuntimeError('harbor not found; run: pip install "harbor==0.25.*"')
    return found


def harbor_version() -> str:
    return subprocess.run([harbor_bin(), "--version"], capture_output=True, text=True).stdout.strip()


def lint(task_dir: Path) -> dict:
    proc = subprocess.run([harbor_bin(), "lint", str(task_dir)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    return {"ok": proc.returncode == 0, "output": ((proc.stdout or "") + (proc.stderr or "")).strip()}


def run_agent(task_dir: Path, agent: str, out_dir: Path, evidence: Path) -> dict:
    """Exactly the judges' command: harbor run -p <task_dir> -a <agent> -k 1 -o <out_dir> --no-delete -y"""
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    proc = subprocess.run(
        [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(out_dir), "--no-delete", "-y"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
    )
    elapsed = round(time.time() - started, 1)
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / f"{agent}-harbor-output.txt").write_text(
        (proc.stdout or "") + "\n" + (proc.stderr or ""), encoding="utf-8"
    )

    rewards = sorted(out_dir.glob("**/verifier/reward.txt"), key=lambda p: p.stat().st_mtime)
    reward = None
    if rewards:
        latest = rewards[-1]
        try:
            reward = float(latest.read_text().strip())
        except ValueError:
            reward = None
        shutil.copy(latest, evidence / f"{agent}-reward.txt")
        for name in ("test-stdout.txt", "pytest.log"):
            src = latest.parent / name
            if src.exists():
                shutil.copy(src, evidence / f"{agent}-verifier-{name}")
        result = latest.parent.parent / "result.json"
        if result.exists():
            shutil.copy(result, evidence / f"{agent}-result.json")
    return {"agent": agent, "reward": reward, "seconds": elapsed, "exit_code": proc.returncode}


def offline_check(spec: dict, image: str, evidence: Path) -> dict:
    """Guide: no test may need external network. Run the feature tests with the reference solution and Docker networking disabled."""
    from .. import runner

    targets = list(spec["feature_files"])
    outcomes = runner.run_suite(image, patch=spec["solution_patch"], feature_files=spec["feature_files"], targets=targets, offline=True)
    mine = {k: v for k, v in outcomes.items() if k.startswith(tuple(targets))}
    failed = sorted(k for k, v in mine.items() if v != "passed")
    result = {"network": "disabled (docker run --network none)", "tests": len(mine), "failed": failed, "passed": bool(mine) and not failed}
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "offline.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def validate(task_dir: Path, work_dir: Path, evidence: Path) -> dict:
    sandbox.check_docker()
    report = {"task": task_dir.name, "harbor": harbor_version()}
    report["lint"] = lint(task_dir)
    (evidence).mkdir(parents=True, exist_ok=True)
    (evidence / "lint.txt").write_text(report["lint"]["output"] or "clean", encoding="utf-8")

    nop = run_agent(task_dir, "nop", work_dir / "nop", evidence)
    oracle = run_agent(task_dir, "oracle", work_dir / "oracle", evidence)
    for result in (nop, oracle):
        if result["reward"] is None:  # test.sh always writes a reward unless the trial itself crashed
            raise sandbox.InfrastructureError(
                f"harbor run -a {result['agent']} produced no reward (exit code {result['exit_code']}); see "
                f"{(evidence / (result['agent'] + '-harbor-output.txt')).as_posix()}")
    report["nop"] = nop
    report["oracle"] = oracle
    report["passed"] = bool(
        report["lint"]["ok"] and nop["reward"] == 0.0 and oracle["reward"] == 1.0
    )
    (evidence / "validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
