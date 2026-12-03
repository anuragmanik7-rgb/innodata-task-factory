"""Stage 7: mutation testing of the reference solution against its feature tests (evidence, not a gate).

The runner (templates/mutate_runner.py) mutates the lines the reference solution adds with 15 operators and records,
per operator, how many sites were eligible, sampled, killed and survived. Every surviving mutant is then classified by
a model call as equivalent, unreachable or a real gap in the tests (`survivor_triage` in mutation.json). That
classification is model judgement and is labelled as such; the score itself is the raw share of killed mutants.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from .. import config, llm, sandbox

MAX_MUTANTS = 150

_SCRIPT = r"""
set -e
cd /app
git apply --whitespace=nowarn /work/patch.diff
cp -r /work/feature/. /app/
git add -A
PYTHONHASHSEED=0 python /work/mutate_runner.py @@MAX@@ /out/mutation.json @@TESTS@@
"""


def run(spec: dict, state: dict, evidence: Path | None, max_mutants: int = MAX_MUTANTS, image: str | None = None) -> dict:
    """Mutate the lines the reference solution adds and rerun the feature tests.

    evidence=None skips writing mutation.json (used while a task is still being synthesized)."""
    image = image or f"tfactory-{spec['id']}:verifier"
    with tempfile.TemporaryDirectory(prefix="tfactory-mut-") as tmp:
        work, out = Path(tmp) / "work", Path(tmp) / "out"
        work.mkdir()
        out.mkdir()
        (work / "patch.diff").write_text(spec["solution_patch"], encoding="utf-8", newline="\n")
        shutil.copy(config.TEMPLATES / "mutate_runner.py", work / "mutate_runner.py")
        for rel, content in spec["feature_files"].items():
            dest = work / "feature" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8", newline="\n")
        script = _SCRIPT.replace("@@MAX@@", str(max_mutants)).replace("@@TESTS@@", " ".join(spec["feature_files"]))
        proc = sandbox.run_script(image, script, mounts={"/work": (work, True), "/out": (out, False)}, timeout=7200)
        result_file = out / "mutation.json"
        if not result_file.exists():
            result = {"total": 0, "killed": 0, "score": None, "error": (proc.stdout + proc.stderr)[-600:], "mutants": []}
        else:
            result = json.loads(result_file.read_text(encoding="utf-8"))
    if evidence is not None:
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "mutation.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def triage(result: dict, contract: str, patch: str, project: str, task_id: str) -> dict:
    """Classify every surviving mutant (equivalent / unreachable / real-gap) with one model call; model judgement."""
    from . import mine

    survivors = [(i, m) for i, m in enumerate(result.get("mutants", [])) if m["status"] == "survived"]
    if not survivors:
        return {"method": "none needed (no survivors)", "survivors": [], "counts": {}}
    listing = "\n".join(f"{k}: {m['file']} line {m['line']} [{m['operator']}] `{m['source']}` -> `{m.get('mutated', '')}`"
                        for k, (_i, m) in enumerate(survivors))
    user = mine.prompt("mutant_triage", PROJECT=project, CONTRACT=contract, PATCH=patch, SURVIVORS=listing)
    rows = []
    try:
        data = llm.extract_json(llm.complete(f"mutant-triage-{task_id}", mine.system_prompt(), user,
                                             max_tokens=8000, effort="medium").text)
        rows = data.get("survivors", []) if isinstance(data, dict) else []
    except (ValueError, json.JSONDecodeError, llm.LLMTruncated, llm.LLMRefusal):
        rows = []
    by_index = {r.get("index"): r for r in rows if isinstance(r, dict)}
    out = []
    for k, (i, m) in enumerate(survivors):
        r = by_index.get(k, {})
        cls = r.get("class") if r.get("class") in ("equivalent", "unreachable", "real-gap") else "unclassified"
        out.append({"mutant": i, "file": m["file"], "line": m["line"], "operator": m["operator"], "source": m["source"],
                    "mutated": m.get("mutated", ""), "class": cls, "reason": str(r.get("reason", ""))[:400]})
    counts: dict[str, int] = {}
    for row in out:
        counts[row["class"]] = counts.get(row["class"], 0) + 1
    return {"method": f"model judgement ({llm.MODEL}) from the contract and the patch; not a proof", "survivors": out,
            "counts": counts}
