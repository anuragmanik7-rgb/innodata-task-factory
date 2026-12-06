"""scripts/preflight.py with a fake command runner: offline, no Docker, no git calls on real clones."""

import importlib.util
import re
from pathlib import Path, PurePosixPath

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("preflight", ROOT / "scripts" / "preflight.py")
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)

HEAD = "a" * 40


def fake_runner(overrides=None):
    """Answers like a healthy Linux host with Docker Engine; `overrides` maps a command prefix to (code, output)."""
    answers = {
        ("git", "--version"): (0, "git version 2.43.0"),
        ("git", "-C", "REPO", "rev-parse", "HEAD"): (0, HEAD),
        ("git", "-C", "CLICK", "cat-file"): (0, ""),
        ("git", "-C", "CLICK", "remote", "get-url"): (0, "https://github.com/pallets/click"),
        ("git", "-C", "CLICK", "rev-parse"): (0, pf.ORIGIN_MAIN),
        ("git", "--no-optional-locks", "-C", "CLICK"): (0, ""),
        ("docker", "version"): (0, "linux/amd64 27.3.1"),
        ("docker", "compose"): (0, "2.29.7"),
        ("docker", "info"): (0, str(16 * 2 ** 30)),
        ("docker", "context"): (0, "unix:///var/run/docker.sock"),
    }
    answers.update(overrides or {})
    calls = []

    def run(cmd, cwd=None, timeout=60):
        calls.append(cmd)
        norm = tuple("REPO" if c == str(run.repo) else "CLICK" if c == str(run.click) else c for c in cmd)
        best = max((k for k in answers if norm[:len(k)] == k), key=len, default=None)
        return answers[best] if best else (127, f"{cmd[0]}: not found on PATH")

    run.calls = calls
    return run


@pytest.fixture
def dirs(tmp_path):
    repo = tmp_path / "tf"
    (repo / "scripts").mkdir(parents=True)
    (repo / "scripts" / "x.sh").write_bytes(b"#!/bin/sh\necho ok\n")
    click = tmp_path / "click-src"
    click.mkdir()
    return repo, click


def make(dirs, mode="native", overrides=None, platform="linux", version=(3, 12, 1), environ=None):
    repo, click = dirs
    runner = fake_runner(overrides)
    runner.repo, runner.click = repo, click
    p = pf.Preflight(repo, click, mode, runner=runner, platform=platform, version_info=version,
                     environ={"PYTHONUTF8": "1"} if environ is None else environ)
    p.run_all()
    return p


def status(p, name):
    found = [s for s, n, _ in p.results if n == name]
    assert found, f"no check named {name!r}: {[n for _, n, _ in p.results]}"
    return found[0]


def detail(p, name):
    return next(d for _, n, d in p.results if n == name)


def test_healthy_linux_host_passes(dirs):
    p = make(dirs)
    assert p.ok, pf.render(p.results)
    assert pf.render(p.results).splitlines()[-1].startswith("[preflight] PASS")
    assert pf.main(["--installed"]) in (0, 1)   # smoke: runs without arguments errors


def test_old_python_fails_native_but_only_warns_for_docker(dirs):
    assert status(make(dirs, version=(3, 10, 12)), "Python >= 3.11") == "FAIL"
    p = make(dirs, mode="docker", version=(3, 10, 12), overrides={})
    assert status(p, "Python >= 3.11") == "WARN"


def test_zip_download_without_git_history_fails(dirs):
    p = make(dirs, overrides={("git", "-C", "REPO", "rev-parse", "HEAD"): (128, "fatal: not a git repository")})
    assert status(p, "repository is a git checkout") == "FAIL"
    assert "git clone" in detail(p, "repository is a git checkout")
    assert not p.ok


def test_crlf_shell_script_fails(dirs):
    (dirs[0] / "scripts" / "x.sh").write_bytes(b"#!/bin/sh\r\necho ok\r\n")
    assert status(make(dirs), "LF line endings in scripts/*.sh") == "FAIL"


def test_missing_click_clone_names_the_fix(tmp_path, dirs):
    repo, _ = dirs
    p = make((repo, tmp_path / "nowhere"))
    assert status(p, "click clone") == "FAIL"
    assert "git clone https://github.com/pallets/click" in detail(p, "click clone")


def test_unpinned_origin_main_fails_with_the_update_ref_command(dirs):
    p = make(dirs, overrides={("git", "-C", "CLICK", "rev-parse"): (0, "b" * 40)})
    assert status(p, "click origin/main pinned") == "FAIL"
    assert f"update-ref refs/remotes/origin/main {pf.ORIGIN_MAIN}" in detail(p, "click origin/main pinned")


def test_click_from_a_fork_or_without_the_commit_fails(dirs):
    p = make(dirs, overrides={("git", "-C", "CLICK", "remote", "get-url"): (0, "https://github.com/someone/click.git")})
    assert status(p, "click origin remote") == "FAIL"
    p = make(dirs, overrides={("git", "-C", "CLICK", "cat-file"): (1, "")})
    assert status(p, "click clone") == "FAIL"


def test_modified_click_tree_fails(dirs):
    p = make(dirs, overrides={("git", "--no-optional-locks", "-C", "CLICK"): (0, " M src/click/core.py")})
    assert status(p, "click working tree clean") == "FAIL"


@pytest.mark.parametrize("message,hint", [
    ("permission denied while trying to connect to the Docker daemon socket", "usermod -aG docker"),
    ("Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?", "not running"),
])
def test_unreachable_docker_explains_why(dirs, message, hint):
    p = make(dirs, overrides={("docker", "version"): (1, message)})
    assert status(p, "Docker daemon reachable") == "FAIL"
    assert hint in detail(p, "Docker daemon reachable")


def test_docker_missing_windows_containers_and_no_compose(dirs):
    assert status(make(dirs, overrides={("docker", "version"): (127, "docker: not found on PATH")}), "Docker CLI") == "FAIL"
    assert status(make(dirs, overrides={("docker", "version"): (0, "windows/amd64 27.0")}), "Linux containers") == "FAIL"
    assert status(make(dirs, overrides={("docker", "compose"): (1, "unknown command")}), "docker compose plugin") == "FAIL"


def test_arm64_and_small_memory_only_warn(dirs):
    p = make(dirs, overrides={("docker", "version"): (0, "linux/arm64 27.3.1"), ("docker", "info"): (0, str(2 ** 32))})
    assert status(p, "x86_64 server") == "WARN"
    assert status(p, "Docker memory") == "WARN"
    assert p.ok


def test_socket_override_and_missing_socket(dirs, tmp_path, monkeypatch):
    sock = tmp_path / "docker.sock"
    sock.write_text("")
    p = make(dirs, mode="docker", environ={"PYTHONUTF8": "1", "TFACTORY_DOCKER_SOCK": str(sock)})
    assert status(p, "Docker socket to mount") == "PASS"
    p = make(dirs, mode="docker", environ={"PYTHONUTF8": "1", "TFACTORY_DOCKER_SOCK": str(tmp_path / "absent.sock")})
    assert status(p, "Docker socket to mount") == "FAIL"
    assert "TFACTORY_DOCKER_SOCK" in detail(p, "Docker socket to mount")
    # Windows: Docker Desktop resolves /var/run/docker.sock in its VM; no socket check
    p = make(dirs, mode="docker", platform="win32")
    assert not [n for _, n, _ in p.results if n == "Docker socket to mount"]


def test_windows_paths_must_be_local_drive_letters():
    p = pf.Preflight(Path(r"\\server\share\tf"), Path(r"C:\Users\me\click-src"), "docker", runner=fake_runner(),
                     platform="win32")
    p.check_paths()
    assert [s for s, n, _ in p.results if n == "repository path"] == ["FAIL"]
    assert [s for s, n, _ in p.results if n == "click clone path"] == ["PASS"]


def test_colon_and_space_in_posix_paths(dirs):
    p = pf.Preflight(PurePosixPath("/home/me/a:b/tf"), PurePosixPath("/home/me/my click"), "docker", runner=fake_runner(),
                     platform="linux")
    p.check_paths()
    assert [s for s, _, _ in p.results] == ["FAIL", "WARN"]


def test_mac_docker_mode_warns_outside_shared_folders():
    p = pf.Preflight(PurePosixPath("/opt/tf"), PurePosixPath("/Users/me/click-src"), "docker", runner=fake_runner(), platform="darwin")
    p.check_paths()
    assert [s for s, _, _ in p.results] == ["WARN", "PASS"]


def test_exit_code_and_ascii_output(dirs, capsys):
    p = make(dirs, overrides={("docker", "compose"): (1, "")})
    assert not p.ok
    text = pf.render(p.results)
    assert text.isascii()
    assert re.search(r"\[preflight\] FAIL: 1 failed", text)
    assert (ROOT / "scripts" / "preflight.py").read_bytes().isascii()
