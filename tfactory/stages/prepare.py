"""Stage 1: verify the starting commit and baseline the repository's own test suite."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path

from .. import config, progress, render, runner, sandbox


def _repo_url(repo: Path) -> str:
    url = sandbox.git(repo, "remote", "get-url", "origin")
    match = re.match(r"(?:git@github\.com:|https://github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
    if not match:
        raise RuntimeError(f"origin remote is not a public GitHub repo: {url}")
    return f"https://github.com/{match.group(1)}.git"


def _license(repo: Path) -> str:
    pyproject = repo / "pyproject.toml"
    if pyproject.exists():
        match = re.search(r'^license\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M)
        if match:
            return match.group(1)
    return "UNKNOWN"


def prepare(repo: Path, commit: str, run_dir: Path) -> dict:
    sandbox.check_docker()

    full = sandbox.git(repo, "rev-parse", f"{commit}^{{commit}}")
    if not re.fullmatch(r"[0-9a-f]{40}", full):
        raise RuntimeError(f"could not resolve a 40-character hash from {commit!r}")
    # Line endings and file modes are ignored: a clone made on Windows (CRLF working files, no exec bits) looks
    # completely modified to git inside a Linux container, although its content is the committed content.
    if sandbox.git(repo, "-c", "core.autocrlf=input", "-c", "core.fileMode=false",
                   "status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("the local clone has uncommitted changes; tasks must not start from a modified repo")

    try:
        tag = sandbox.git(repo, "describe", "--tags", "--exact-match", full)
    except RuntimeError:
        tag = None

    state = {
        "repo_name": _repo_url(repo).rsplit("/", 1)[-1].removesuffix(".git"),
        "repo_url": _repo_url(repo),
        "repo_web": _repo_url(repo).removesuffix(".git"),
        "commit": full,
        "tag": tag,
        "license": _license(repo),
        "committed": sandbox.git(repo, "log", "-1", "--format=%cI", full),
    }
    state["image"] = f"tfactory-{state['repo_name']}-{full[:7]}:verifier"

    progress.log(f"prepare: {state['repo_name']} at {full} (tag {tag}), clean working tree")
    # Build the verifier image from the same Dockerfile every task will ship.
    with progress.stage("build verifier image", state["image"]), tempfile.TemporaryDirectory(prefix="tfactory-img-") as tmp:
        ctx = Path(tmp)
        (ctx / "env").mkdir()
        (ctx / "tests").mkdir()
        render.render_image_files(ctx / "env", ctx / "tests", state)
        sandbox.build_image(state["image"], ctx / "tests", run_dir / "logs" / "image-build.log")

    # Baseline: every existing test must pass at this commit (guide requirement).
    with progress.stage("baseline", f"existing test suite, {config.STABILITY_RUNS} runs"):
        runs = [
            runner.run_suite(state["image"], keep_logs_in=run_dir / "logs" / f"baseline-{i}")
            for i in range(config.STABILITY_RUNS)
        ]
    ids = set(runs[0])
    unstable_ids = sorted(ids ^ set().union(*map(set, runs)))
    failing = sorted(
        {t for r in runs for t, o in r.items() if o in ("failed", "error")}
    )
    if failing:
        raise RuntimeError(
            f"{len(failing)} existing tests do not pass at {full[:12]} in the verifier image, "
            f"e.g. {failing[:3]}. Fix the environment, not the tests."
        )

    stable_pass = sorted(t for t in ids if all(r.get(t) == "passed" for r in runs))
    state.update(
        baseline={
            "runs": len(runs),
            "stable_passing": len(stable_pass),
            "skipped": sum(1 for o in runs[0].values() if o == "skipped"),
            "unstable_ids": unstable_ids,
        }
    )

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    (run_dir / "baseline_passing.json").write_text(json.dumps(stable_pass), encoding="utf-8")

    # The baseline proof ("all existing tests pass at the base commit") is part of the evidence.
    keep = config.ROOT / "evidence" / "prepare"
    shutil.rmtree(keep, ignore_errors=True)
    shutil.copytree(run_dir / "logs", keep / "logs")
    (keep / "baseline.json").write_text(
        json.dumps({"commit": full, "tag": tag, **state["baseline"], "image_dockerfile": "tests/Dockerfile of every task"}, indent=1),
        encoding="utf-8",
    )
    return state
