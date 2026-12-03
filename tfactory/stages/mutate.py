"""Stage 7: mutation testing of the reference solution against its feature tests (evidence, not a gate)."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from .. import config, sandbox

MAX_MUTANTS = 40

_SCRIPT = r"""
set -e
cd /app
git apply --whitespace=nowarn /work/patch.diff
cp -r /work/feature/. /app/
git add -A
python /work/mutate_runner.py @@MAX@@ /out/mutation.json @@TESTS@@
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
        proc = sandbox.run_script(image, script, mounts={"/work": (work, True), "/out": (out, False)}, timeout=3600)
        result_file = out / "mutation.json"
        if not result_file.exists():
            result = {"total": 0, "killed": 0, "score": None, "error": (proc.stdout + proc.stderr)[-600:], "mutants": []}
        else:
            result = json.loads(result_file.read_text(encoding="utf-8"))
    if evidence is not None:
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "mutation.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result
