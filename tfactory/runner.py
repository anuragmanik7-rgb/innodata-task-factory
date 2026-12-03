"""Run a repository's test suite inside the verifier image and collect per-test outcomes."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from . import config, sandbox

_SCRIPT = r"""
cd /app
if [ -f /work/patch.diff ]; then git apply --whitespace=nowarn /work/patch.diff || exit 97; fi
if [ -d /work/feature ]; then cp -r /work/feature/. /app/; fi
OUTCOMES_JSON=/out/outcomes.json PYTHONPATH=/work python -m pytest -p outcome_plugin \
    -q --no-header -p no:cacheprovider --maxfail=1000000 tests > /out/pytest.log 2>&1
tail -n 1 /out/pytest.log
"""


def run_suite(
    image: str,
    patch: str | None = None,
    feature_files: dict[str, str] | None = None,
    keep_logs_in: Path | None = None,
) -> dict[str, str]:
    """Return {pytest node id: outcome}. Optionally apply a patch and add feature test files."""
    with tempfile.TemporaryDirectory(prefix="tfactory-") as tmp:
        work = Path(tmp) / "work"
        out = Path(tmp) / "out"
        work.mkdir()
        out.mkdir()
        shutil.copy(config.TEMPLATES / "outcome_plugin.py", work / "outcome_plugin.py")
        if patch:
            (work / "patch.diff").write_text(patch, encoding="utf-8", newline="\n")
        for rel, content in (feature_files or {}).items():
            dest = work / "feature" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8", newline="\n")

        proc = sandbox.run_script(
            image, _SCRIPT, mounts={"/work": (work, True), "/out": (out, False)}
        )
        if proc.returncode == 97:
            raise RuntimeError("patch does not apply to the base commit")
        outcomes_path = out / "outcomes.json"
        if not outcomes_path.exists():
            raise RuntimeError(
                "pytest produced no outcomes: " + (proc.stdout + proc.stderr)[-800:]
            )
        if keep_logs_in:
            keep_logs_in.mkdir(parents=True, exist_ok=True)
            shutil.copy(out / "pytest.log", keep_logs_in / "pytest.log")
        return json.loads(outcomes_path.read_text(encoding="utf-8"))
