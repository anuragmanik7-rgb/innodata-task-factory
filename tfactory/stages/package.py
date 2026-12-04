"""Stage 5: render a task spec into a Harbor task folder and derive its test lists."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .. import config, render, runner, sandbox


def check_spec(spec: dict) -> None:
    for key in ("id", "title", "summary", "instruction_md", "solution_patch", "feature_files"):
        if not spec.get(key):
            raise ValueError(f"task spec is missing {key!r}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,60}", spec["id"]):
        raise ValueError("task id must be kebab-case")

    touched = re.findall(r"^diff --git a/(\S+) b/", spec["solution_patch"], re.M)
    if not touched:
        raise ValueError("solution patch has no file changes")
    if any(p.startswith("tests/") for p in touched):
        raise ValueError(f"solution patch must not touch tests/: {touched}")

    for rel in spec["feature_files"]:
        if not rel.startswith("tests/") or not rel.endswith(".py"):
            raise ValueError(f"feature test path must be tests/*.py: {rel}")

    # Harbor reads these files with the platform default encoding on Windows, so keep them ASCII.
    for key in ("title", "summary", "instruction_md"):
        if not spec[key].isascii():
            bad = sorted({c for c in spec[key] if ord(c) > 127})[:6]
            raise ValueError(f"{key} must be ASCII only; refer to other characters by code point (U+0665), not literally: {bad}")

    # instruction.md is the only thing the evaluated AI sees: no test names, no solution code.
    text = spec["instruction_md"]
    leaks = []
    for rel, content in spec["feature_files"].items():
        if Path(rel).name in text:
            leaks.append(Path(rel).name)
        leaks += [n for n in re.findall(r"def (test_\w+)", content) if n in text]
    if "```diff" in text or re.search(r"^diff --git", text, re.M):
        leaks.append("diff block")
    if leaks:
        raise ValueError(f"instruction.md leaks test/solution details: {sorted(set(leaks))}")


def task_description(spec: dict) -> str:
    """The one-line description in task.toml: the title of the final instruction.md.

    Taken from the description the agent reads (written from the final contract), never from the mined candidate's
    summary, which can name an API the contract later changed."""
    for line in spec["instruction_md"].splitlines():
        m = re.match(r"#\s+(.+?)\s*#*\s*$", line)
        if m:
            return m.group(1).replace("`", "").strip()
    return spec["title"]


def derive_test_lists(image: str, spec: dict, evidence: Path) -> dict:
    """Run baseline and reference solution N times in the verifier image; keep stable results only."""
    n = config.STABILITY_RUNS
    feature_prefixes = tuple(f"{rel}::" for rel in spec["feature_files"])
    base = [runner.run_suite(image, feature_files=spec["feature_files"]) for _ in range(n)]
    sol = [
        runner.run_suite(
            image,
            patch=spec["solution_patch"],
            feature_files=spec["feature_files"],
            keep_logs_in=evidence / f"oracle-run-{i}",
        )
        for i in range(n)
    ]

    def passes(runs, test):
        return all(r.get(test) == "passed" for r in runs)

    def never_passes(runs, test):
        return all(r.get(test) != "passed" for r in runs)

    all_ids = set(sol[0])
    feature_ids = sorted(t for t in all_ids if t.startswith(feature_prefixes))
    f2p = [t for t in feature_ids if passes(sol, t) and never_passes(base, t)]
    # pass_to_pass: everything that passes both before and after, including guard tests in the
    # new feature file that pin behaviour which must stay unchanged.
    p2p = sorted(t for t in all_ids if passes(sol, t) and passes(base, t))
    problems = {
        "feature_tests_failing_with_solution": [t for t in feature_ids if not passes(sol, t)],
        "flaky_feature_tests": [
            t for t in feature_ids if passes(sol, t) and not (passes(base, t) or never_passes(base, t))
        ],
        # existing tests that pass on the base commit but not with the reference solution
        "regressions_with_solution": sorted(
            t for t in set(base[0])
            if not t.startswith(feature_prefixes) and passes(base, t) and not passes(sol, t)
        ),
        "unstable_ids": sorted(set().union(*map(set, base + sol)) - set.intersection(*map(set, base + sol))),
    }
    return {"f2p": f2p, "p2p": p2p, "problems": problems, "runs_each": n}


def package(spec: dict, state: dict, task_dir: Path, evidence_dir: Path) -> dict:
    check_spec(spec)
    if task_dir.exists():
        shutil.rmtree(task_dir)
    (task_dir / "environment").mkdir(parents=True)
    (task_dir / "solution").mkdir()
    (task_dir / "tests" / "feature").mkdir(parents=True)

    render.render_image_files(task_dir / "environment", task_dir / "tests", state)
    render.write(task_dir / "instruction.md", spec["instruction_md"].rstrip() + "\n")
    render.write(task_dir / "solution" / "patch.diff", spec["solution_patch"].rstrip("\n") + "\n")
    render.write(task_dir / "solution" / "solve.sh", render.template("solve.sh"))
    render.write(task_dir / "tests" / "test.sh", render.template("test.sh"))
    for name in ("grade.py", "outcome_plugin.py"):
        render.write(task_dir / "tests" / name, render.template(name))
    for rel, content in spec["feature_files"].items():
        render.write(task_dir / "tests" / "feature" / rel, content)

    keywords = json.dumps(["python", "pytest", state["repo_name"], *spec.get("keywords", [])])
    render.write(
        task_dir / "task.toml",
        render.fill(
            render.template("task.toml"),
            {
                "TASK_ID": spec["id"],
                "AUTHOR": config.TASK_AUTHOR,
                "DESCRIPTION": render.toml_str(task_description(spec)),
                "KEYWORDS": keywords,
                "REPO_WEB": state["repo_web"],
                "BASE_COMMIT": state["commit"],
                "TAG": state.get("tag") or "",
                "LICENSE": state["license"],
                "DIFFICULTY": spec.get("difficulty", "medium"),
            },
        ),
    )

    # Build the verifier image from the task's own tests/ folder, then derive the test lists in it.
    image = f"tfactory-{spec['id']}:verifier"
    sandbox.build_image(image, task_dir / "tests", evidence_dir / "image-build.log")
    lists = derive_test_lists(image, spec, evidence_dir)

    problems = {k: v for k, v in lists["problems"].items() if v}
    if problems or not lists["f2p"]:
        raise RuntimeError("task failed test-list derivation: " + json.dumps(problems or "no fail_to_pass tests", indent=1)[:1500])

    (task_dir / "tests" / "fail_to_pass.json").write_text(json.dumps(lists["f2p"], indent=1) + "\n", encoding="utf-8", newline="\n")
    (task_dir / "tests" / "pass_to_pass.json").write_text(json.dumps(lists["p2p"], indent=1) + "\n", encoding="utf-8", newline="\n")
    summary = {"task": spec["id"], "fail_to_pass": len(lists["f2p"]), "pass_to_pass": len(lists["p2p"]), "runs_each": lists["runs_each"]}
    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / "test_lists.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary
