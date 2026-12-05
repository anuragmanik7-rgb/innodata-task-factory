"""Static checks on the fresh-clone verify scripts (they are run by hand or in CI, not by the unit tests)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_powershell_verify_writes_utf8_without_bom():
    # Windows PowerShell 5.1 writes a byte-order mark with `-Encoding utf8`; json.load then fails on the result file.
    text = (ROOT / "scripts" / "verify-fresh-clone.ps1").read_text(encoding="utf-8")
    assert not re.search(r"(Set-Content|Add-Content|Out-File)[^\n]*-Encoding\s+utf8", text, re.IGNORECASE)
    assert "UTF8Encoding $false" in text
    assert "verify-result.json" in text and "WriteAllText" in text


def test_linux_ci_workflow_runs_the_bash_check_without_secrets():
    text = (ROOT / ".github" / "workflows" / "verify-fresh-clone.yml").read_text(encoding="utf-8")
    assert "ubuntu-latest" in text
    assert "scripts/verify-fresh-clone.sh" in text
    assert "secrets." not in text and "ANTHROPIC_API_KEY" not in text
    assert "upload-artifact" in text
