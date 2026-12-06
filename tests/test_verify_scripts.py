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


def test_verify_scripts_run_the_preflight_before_cloning():
    for name, clone in (("verify-fresh-clone.sh", 'git clone -q "$REPO"'), ("verify-fresh-clone.ps1", "git clone -q $repo")):
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "preflight.py" in text and "--installed" in text, name
        assert text.index("preflight.py") < text.index(clone), name
        assert "TFACTORY_SKIP_PREFLIGHT" in text, name
        # the replay repeats the committed run's options, --exclude and --issue-style alike
        assert "--exclude" in text and "--issue-style" in text, name


def test_bash_verify_stops_when_venv_or_pip_fail():
    text = (ROOT / "scripts" / "verify-fresh-clone.sh").read_text(encoding="utf-8")
    assert re.search(r'-m venv \.venv[^\n]*\|\| \{', text)
    assert re.search(r'pip install -q -e \.[^\n]*\|\| \{', text)


def test_docker_run_socket_is_overridable_and_checks_are_early():
    sh = (ROOT / "scripts" / "docker-run.sh").read_text(encoding="utf-8")
    assert 'SOCK="${TFACTORY_DOCKER_SOCK:-/var/run/docker.sock}"' in sh
    assert '-v "$SOCK:/var/run/docker.sock"' in sh
    assert sh.index("docker version") < sh.index("docker build")
    ps = (ROOT / "scripts" / "docker-run.ps1").read_text(encoding="utf-8")
    assert ps.index("docker version") < ps.index("docker build")


def test_shell_scripts_are_lf_and_ascii():
    for p in (ROOT / "scripts").iterdir():
        data = p.read_bytes()
        assert data.isascii(), p.name
        if p.suffix in (".sh", ".py"):
            assert b"\r\n" not in data, p.name
